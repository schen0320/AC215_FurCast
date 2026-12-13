"""Fixed Coxnet coefficients with independently replaceable Breslow baselines.

No coefficient estimator is fitted here. Times are positive follow-up durations;
event codes are 0=censored, 1=adoption, 2=other exit. Predictions use the real
FurCast competing-risk conversion on its unchanged daily 0..90 grid.
"""
from dataclasses import dataclass, field
import hashlib
import json

import numpy as np
import pandas as pd
from sksurv.linear_model.coxph import BreslowEstimator

from los_cox import eval_metrics as em
from los_cox.models.base import combine_cause_specific

CAUSES = (("adopt", 1), ("other", 2))


def _array(value, ndim, name):
    try:
        result = np.array(value, dtype=np.float64, copy=True)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric") from exc
    if result.ndim != ndim or not np.isfinite(result).all():
        raise ValueError(f"{name} must be finite and {ndim}-dimensional")
    return result


def _readonly(value):
    value.setflags(write=False)
    return value


def _features(X, n_features):
    X = _array(X, 2, "X")
    if X.shape[1] != n_features:
        raise ValueError("X feature count differs from the frozen coefficients")
    return X


def _outcomes(time, event, n):
    time = _array(time, 1, "time")
    event = _array(event, 1, "event")
    if n < 1 or len(time) != n or len(event) != n:
        raise ValueError("nonempty X/time/event must have matching lengths")
    if (time <= 0).any() or not np.isin(event, (0, 1, 2)).all():
        raise ValueError("time must be positive; event codes must be 0, 1, or 2")
    return time, event.astype(np.int8)


def _risk(eta):
    try:
        with np.errstate(over="raise", under="raise", invalid="raise"):
            risk = np.exp(eta)
    except FloatingPointError as exc:
        raise ValueError("fixed linear predictor has unrepresentable exp(eta)") from exc
    if not np.isfinite(risk).all() or (risk <= 0).any():
        raise ValueError("risk scores must be finite and strictly positive")
    return risk


@dataclass(frozen=True)
class FixedBaselineCox:
    """Two frozen beta/offset/alpha sets and two right-continuous step baselines.

    Baseline hazard is zero before the first recorded time and held constant
    after the last time. Such tail evaluation does not establish follow-up
    support: consult ``support_`` after recalibration. ``raw`` is unused.
    """

    coefs: np.ndarray
    offsets: np.ndarray
    alphas: np.ndarray
    baselines: tuple
    support_: pd.DataFrame | None = field(default=None, repr=False, compare=False)

    def __post_init__(self):
        coefs = _array(self.coefs, 2, "coefs")
        offsets = _array(self.offsets, 1, "offsets")
        alphas = _array(self.alphas, 1, "alphas")
        if coefs.shape[0] != 2 or coefs.shape[1] < 1 or offsets.shape != (2,) or alphas.shape != (2,):
            raise ValueError("exactly two causes with equal nonempty feature counts are required")
        if (alphas < 0).any() or len(self.baselines) != 2:
            raise ValueError("two baselines and nonnegative alphas are required")
        steps = []
        for times, cumulative in self.baselines:
            times = _array(times, 1, "baseline times")
            cumulative = _array(cumulative, 1, "baseline cumulative hazard")
            if not len(times) or times.shape != cumulative.shape or (times < 0).any():
                raise ValueError("nonempty matching nonnegative baseline times are required")
            if (np.diff(times) <= 0).any() or (cumulative < 0).any() or (np.diff(cumulative) < 0).any():
                raise ValueError("baseline times must increase and cumulative hazard must not decrease")
            steps.append((_readonly(times), _readonly(cumulative)))
        object.__setattr__(self, "coefs", _readonly(coefs))
        object.__setattr__(self, "offsets", _readonly(offsets))
        object.__setattr__(self, "alphas", _readonly(alphas))
        object.__setattr__(self, "baselines", tuple(steps))
        if self.support_ is not None:
            object.__setattr__(self, "support_", self.support_.copy(deep=True))

    def linear_predictors(self, X):
        X = _features(X, self.coefs.shape[1])
        eta = X @ self.coefs.T - self.offsets
        if not np.isfinite(eta).all():
            raise ValueError("fixed linear predictors must be finite")
        return eta

    def cumulative_hazards(self, X):
        eta = self.linear_predictors(X)
        risk = _risk(eta)
        hazards = []
        for k, (times, cumulative) in enumerate(self.baselines):
            indices = np.searchsorted(times, em.GRID, side="right") - 1
            step = np.zeros(len(em.GRID), dtype=float)
            valid = indices >= 0
            step[valid] = cumulative[indices[valid]]
            with np.errstate(over="ignore", invalid="ignore"):
                hazard = risk[:, k, None] * step[None, :]
            if not np.isfinite(hazard).all():
                raise ValueError("predicted cumulative hazard must be finite")
            hazards.append(hazard)
        return tuple(hazards)

    def predict_curves(self, X, raw=None):
        return combine_cause_specific(*self.cumulative_hazards(X))

    def coefficient_hash(self):
        return hash_coefficients(self)

    def __reduce__(self):
        # Re-enter validation/copying on pickle/joblib reload, preserving the
        # read-only coefficient contract instead of accepting writable arrays.
        return (type(self), (self.coefs, self.offsets, self.alphas, self.baselines, self.support_))


def hash_coefficients(model):
    """Stable SHA256 of both beta vectors, offsets, selected alphas and shapes."""
    digest = hashlib.sha256()
    for name in ("coefs", "offsets", "alphas"):
        value = np.asarray(getattr(model, name), dtype="<f8", order="C")
        digest.update(json.dumps([name, list(value.shape)], separators=(",", ":")).encode())
        digest.update(value.tobytes(order="C"))
    return digest.hexdigest()


def extract_fixed_cox(model):
    """Copy selected coefficients/offsets/native baselines without refitting.

    Accepts the real CauseSpecificCox or its CoxCS wrapper. A one-alpha model
    may omit selection attributes; a multi-alpha path requires an exact stored
    selection. Interpolation and normalized Coxnet fits are rejected.
    """
    source = model if hasattr(model, "m_adopt") else getattr(model, "model", None)
    if source is None:
        raise ValueError("expected a CauseSpecificCox or CoxCS wrapper")
    coefs, offsets, alphas, baselines = [], [], [], []
    for name, _ in CAUSES:
        fitted = getattr(source, f"m_{name}")
        if getattr(fitted, "normalize", False):
            raise ValueError("normalized Coxnet baseline convention is unsupported")
        path = _array(fitted.alphas_, 1, "native alpha path")
        selected = getattr(source, f"alpha_{name}", None)
        if selected is None:
            if len(path) != 1:
                raise ValueError("multi-alpha paths require an explicit selected alpha")
            selected = float(path[0])
        indices = np.flatnonzero(path == float(selected))
        if len(indices) != 1:
            raise ValueError("selected alpha must exactly identify one fitted path entry")
        index = int(indices[0])
        if fitted._baseline_models is None or len(fitted._baseline_models) != len(path):
            raise ValueError("native Coxnet baseline models are missing")
        native = fitted._baseline_models[index]
        # Native prediction uses isclose internally: refuse a different nearby
        # baseline rather than silently combining it with the selected beta.
        if fitted._get_baseline_model(float(selected)) is not native:
            raise ValueError("native baseline selection is ambiguous at this alpha")
        coefs.append(np.asarray(fitted.coef_)[:, index])
        offsets.append(float(np.asarray(fitted.offset_)[index]))
        alphas.append(float(path[index]))
        step = native.cum_baseline_hazard_
        baselines.append((step.x, step.y))
    return FixedBaselineCox(coefs, offsets, alphas, baselines)


def fit_breslow(linear_predictor, time, event):
    """Fit only a baseline via the installed sksurv BreslowEstimator.

    Here ``event`` is a single-cause boolean/0-or-1 indicator. Competing exits
    are censored at their observed time by the caller, never removed.
    """
    eta = _array(linear_predictor, 1, "linear_predictor")
    times = _array(time, 1, "time")
    flags = np.asarray(event)
    if not len(eta) or len(times) != len(eta) or flags.shape != eta.shape:
        raise ValueError("nonempty eta/time/event must have matching lengths")
    if (times <= 0).any() or not np.isin(flags, (False, True)).all():
        raise ValueError("positive times and binary cause events are required")
    risk = _risk(eta)
    with np.errstate(over="ignore"):
        total_risk = risk.sum()
    if not np.isfinite(total_risk):
        raise ValueError("total Breslow risk-set weight is not representable")
    native = BreslowEstimator().fit(eta, flags.astype(bool), times)
    step = native.cum_baseline_hazard_
    if not np.isfinite(step.y).all() or (step.y < 0).any() or (np.diff(step.y) < 0).any():
        raise ValueError("Breslow baseline is not finite/nondecreasing")
    return np.array(step.x, copy=True), np.array(step.y, copy=True)


def riskset_support(model, X, time, event, *, min_at_risk=1):
    """Long daily table: Y(t)=sum I(T>=t), weighted risk and cause support.

    ``supported`` requires t within observed follow-up, the requested risk-set
    size, and at least one observed event of that cause by t. Constant-tail
    predictions beyond last follow-up are therefore explicitly unsupported.
    This helper does not choose the experiment's minimum acceptable support.
    """
    if isinstance(min_at_risk, bool) or not isinstance(min_at_risk, (int, np.integer)) or min_at_risk < 1:
        raise ValueError("min_at_risk must be a positive integer")
    eta = model.linear_predictors(X)
    time, event = _outcomes(time, event, len(eta))
    risk = _risk(eta)
    with np.errstate(over="ignore"):
        total_risk = risk.sum(axis=0)
    if not np.isfinite(total_risk).all():
        raise ValueError("total risk-set weight is not representable")
    rows = []
    for k, (name, code) in enumerate(CAUSES):
        for day in em.GRID:
            at_risk = time >= day
            n_at_risk = int(at_risk.sum())
            cause_before = int(((event == code) & (time <= day)).sum())
            known = bool(day <= time.max())
            rows.append({"cause": name, "event_code": code, "day": int(day),
                         "n_at_risk": n_at_risk, "risk_sum": float(risk[at_risk, k].sum()),
                         "events_at_time": int(((event == code) & (time == day)).sum()),
                         "cumulative_cause_events": cause_before,
                         "known_followup_support": known,
                         "minimum_riskset_met": n_at_risk >= min_at_risk,
                         "supported": known and n_at_risk >= min_at_risk and cause_before > 0})
    return pd.DataFrame(rows)


def clone_with_recent_baseline(fixed, X, time, event, *, min_at_risk=1):
    """Replace two baselines; beta, offset and selected alpha remain identical."""
    if not isinstance(fixed, FixedBaselineCox):
        raise TypeError("fixed must come from extract_fixed_cox or FixedBaselineCox")
    before = hash_coefficients(fixed)
    eta = fixed.linear_predictors(X)
    time, event = _outcomes(time, event, len(eta))
    baselines = tuple(fit_breslow(eta[:, k], time, event == code) for k, (_, code) in enumerate(CAUSES))
    support = riskset_support(fixed, X, time, event, min_at_risk=min_at_risk)
    clone = FixedBaselineCox(fixed.coefs, fixed.offsets, fixed.alphas, baselines, support)
    if hash_coefficients(clone) != before or hash_coefficients(fixed) != before:
        raise RuntimeError("fixed coefficients/offsets/alphas changed")
    return clone
