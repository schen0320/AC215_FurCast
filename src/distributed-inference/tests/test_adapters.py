"""Exercise serving adapters with small inputs and substituted model constructors."""
import io
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from furcast_serving import predictors


class AdapterTests(unittest.TestCase):
    def test_photo_adapters_decode_images_and_reuse_one_predictor(self):
        photo = io.BytesIO()
        Image.new("RGB", (4, 3)).save(photo, format="PNG")
        cases = (
            ("breed_identification.predict", "BreedPredictor", predictors.load_breed,
             (Path("/models/best_model.pth"),), {}, {"top_k": 3}),
            ("pawpularity_baseline", "PhotoPredictor", predictors.load_pawpularity,
             (Path("/models"),), {"threads": 2}, {}),
        )
        for module, name, load, args, kwargs, predict_kwargs in cases:
            with self.subTest(model=name):
                factory = Mock()
                sizes = []

                def predict(image, **options):
                    sizes.append(image.size)
                    self.assertEqual(options, predict_kwargs)
                    return {"fixture": True}

                factory.return_value.predict_image.side_effect = predict
                with patch.dict(sys.modules, {module: SimpleNamespace(**{name: factory})}):
                    run = load(Path("/models"))
                for _ in range(2):
                    self.assertEqual(run(photo.getvalue()), {"fixture": True})
                factory.assert_called_once_with(*args, **kwargs)
                self.assertEqual(sizes, [(4, 3), (4, 3)])
                with self.assertRaises(Exception):
                    run(b"not an image")

    def test_austin_loads_both_models_warms_up_and_serializes_predictions(self):
        schema = Mock()
        schema.model_validate_json.return_value = "warmup"
        schema.model_validate.return_value = "validated"
        output = Mock()
        output.model_dump.return_value = {"p_adopt_next30": 0.6}
        predict = Mock(return_value=output)
        make = Mock(return_value=predict)
        load = Mock(side_effect=["preprocessor", "cox"])
        adoption = Mock(return_value="adoption")
        modules = {
            "los_cox.artifacts": SimpleNamespace(load_artifact=load),
            "los_cox_deploy.prediction_schema": SimpleNamespace(PredictionInput=schema),
            "server": SimpleNamespace(make_predictor=make),
            "artifacts": SimpleNamespace(read_adoption_model=adoption),
        }
        # Other service images deliberately do not package Austin's sample JSON.
        # Use the read-only test checkout for this unit test's warm-up input.
        with patch.dict(sys.modules, modules), patch.object(predictors, "ROOT", Path(__file__).resolve().parents[3]):
            run = predictors.load_austin(Path("/models"))
        self.assertEqual([call.args[0] for call in load.call_args_list],
                         [Path("/models/train_fitted_preprocessor.joblib"), Path("/models/M1.joblib")])
        adoption.assert_called_once_with(Path("/models/lgbm"))
        make.assert_called_once_with(("preprocessor", "cox"), "adoption")
        predict.assert_called_once_with("warmup")
        body = Mock()
        body.model_dump.return_value = {"episode_id": "one"}
        self.assertEqual(run(body), {"p_adopt_next30": 0.6})
        schema.model_validate.assert_called_once_with({"episode_id": "one"})
        output.model_dump.assert_called_once_with(mode="json")

    def test_loader_materializes_selected_model_and_preserves_thread_configuration(self):
        for model in ("breed", "pawpularity", "austin"):
            with self.subTest(model=model), patch.dict(os.environ, {"OMP_NUM_THREADS": "4"}), \
                    patch.object(predictors, "materialize", return_value=Path("/models")) as materialize, \
                    patch.object(predictors, "load_" + model, return_value="ready") as load:
                self.assertEqual(predictors.loader_for(model)(), "ready")
                materialize.assert_called_once_with(model)
                load.assert_called_once_with(Path("/models"))
                self.assertEqual(os.environ["OMP_NUM_THREADS"], "4")
