# Breed Identification model summary

The FurCast breed component uses ImageNet-pretrained EfficientNet-B3 transfer
learning on the cleaned Oxford-IIIT Pet dataset. The fixed manifest contains
7,349 rows covering 37 cat and dog breeds: 2,922 training, 730 validation,
3,669 held-out test, and 28 excluded rows. Model selection uses validation data;
the test set is used only for final evaluation.

The selected model achieved 93.84% Top-1 accuracy, 99.32% Top-3 accuracy, and
0.9380 Macro F1 on the Oxford test set. On the separate 86-image external
convenience sample it achieved 88.37% Top-1 and 97.67% Top-3 accuracy. The API
accepts one JPEG or PNG and returns three candidate breeds, scores, uncertainty
signals, and model provenance.

Limitations: this is a closed-set classifier. It cannot reliably identify
mixed-breed pets or breeds outside its training classes. Softmax outputs are
uncalibrated and are not proof of ancestry; shelter staff must confirm or edit
the result.

Detailed test metrics, confusion analysis, baseline records, and external-photo
results are in `docs/reports/breed_identification/`. The UI screenshot is
`docs/figures/breed_ui_running.png`; compact validation evidence is in
`docs/evidence/breed_identification/`.
