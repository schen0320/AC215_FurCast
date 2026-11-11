"""Deterministic CLI test double; never represents trained-model validation."""
import json
import sys

args = sys.argv[1:]
if '--image' in args:
    from PIL import Image
    with Image.open(args[args.index('--image') + 1]) as image:
        image.load()
        assert image.size == (8, 8)
if '--split' in args:
    row = int(args[args.index('--row') + 1])
    if row == 999:
        raise SystemExit('synthetic missing row')
    output = dict(split=args[args.index('--split') + 1], matrix_row=row,
                  p_slow=0.75, threshold=0.6, predicted_slow=1)
elif '--checkpoint' in args:
    output = dict(image=args[args.index('--image') + 1],
                  predictions=[dict(breed='pug', probability=0.9)],
                  assessment=dict(is_uncertain=False))
else:
    output = dict(pawpularity_prediction_raw=55.5, display_score_1_100=55.5,
                  meaning='Estimated photo/profile engagement; not adoption probability.')
print(json.dumps(output))
