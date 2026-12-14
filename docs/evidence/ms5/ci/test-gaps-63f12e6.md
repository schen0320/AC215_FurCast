# Backend test gaps

Commit: `63f12e62fc0259607b4ad39c067809f8440591df`

Combined line coverage: **71.95%**; required: **70%**.

Generated from the same run's coverage.json. Partial functions have unexecuted branches/lines;
untested functions have no executed executable body lines. This is not model accuracy.

| Module | Covered / executable lines | Coverage | Missing lines |
| --- | ---: | ---: | --- |
| `src/deploy/cloud-run/austin/artifacts.py` | 34 / 81 | 41.98% | 14, 25, 29, 32, 40, 42, 43, 44, 45, 46, 47, 49, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 65, 76, 77, 79, 80, 81, 82, 83, 93, 94, 98, 99, 100, 102, 104, 105, 106, 107, 108, 109, 110, 111, 112, 113 |
| `src/deploy/cloud-run/austin/server.py` | 82 / 99 | 82.83% | 45, 49, 53, 59, 62, 66, 67, 121, 122, 123, 125, 126, 127, 128, 129, 130, 134 |
| `src/distributed-inference/furcast_serving/__init__.py` | 0 / 0 | 100.00% | none |
| `src/distributed-inference/furcast_serving/artifacts.py` | 42 / 44 | 95.45% | 32, 38 |
| `src/distributed-inference/furcast_serving/gateway.py` | 87 / 92 | 94.57% | 40, 51, 73, 78, 79 |
| `src/distributed-inference/furcast_serving/http.py` | 83 / 87 | 95.40% | 62, 65, 70, 84 |
| `src/distributed-inference/furcast_serving/predictors.py` | 41 / 41 | 100.00% | none |
| `src/distributed-inference/furcast_serving/schemas.py` | 31 / 31 | 100.00% | none |
| `src/distributed-inference/furcast_serving/service.py` | 69 / 75 | 92.00% | 60, 62, 94, 99, 101, 102 |
| `src/firebase-bff/app.py` | 618 / 715 | 86.43% | 79, 86, 87, 109, 114, 116, 118, 119, 136, 196, 199, 218, 219, 261, 266, 267, 276, 277, 300, 323, 340, 346, 354, 358, 363, 373, 374, 388, 413, 415, 471, 503, 532, 533, 549, 564, 571, 572, 573, 574, 642, 648, 692, 710, 739, 745, 748, 750, 756, 757, 758, 759, 760, 761, 772, 774, 776, 790, 791, 792, 801, 803, 824, 837, 839, 841, 871, 885, 886, 887, 888, 889, 890, 891, 892, 893, 894, 899, 908, 910, 911, 912, 913, 914, 915, 916, 918, 928, 929, 930, 931, 933, 934, 935, 937, 938, 940 |
| `src/firebase-bff/backfill_photo_scores.py` | 48 / 69 | 69.57% | 28, 29, 30, 31, 32, 33, 34, 35, 45, 64, 70, 77, 87, 88, 89, 90, 92, 94, 95, 96, 101 |
| `src/firebase-bff/domain.py` | 58 / 58 | 100.00% | none |
| `src/firebase-bff/llm_text.py` | 203 / 223 | 91.03% | 38, 39, 40, 43, 44, 45, 46, 47, 48, 51, 52, 53, 54, 55, 129, 154, 296, 314, 332, 338 |
| `src/firebase-bff/models.py` | 137 / 137 | 100.00% | none |
| `src/firebase-bff/smoke_staff_text.py` | 0 / 18 | 0.00% | 2, 3, 5, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 20, 21, 24, 25 |
| `src/firebase-bff/store.py` | 62 / 181 | 34.25% | 53, 56, 59, 60, 61, 62, 64, 67, 68, 69, 70, 71, 72, 73, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 88, 89, 90, 91, 92, 94, 97, 98, 101, 102, 104, 105, 106, 107, 108, 109, 111, 114, 116, 117, 118, 119, 120, 130, 131, 132, 133, 134, 136, 137, 138, 139, 140, 141, 142, 143, 145, 148, 149, 150, 151, 152, 153, 154, 155, 156, 159, 160, 161, 165, 166, 169, 172, 175, 178, 179, 182, 185, 187, 188, 189, 190, 191, 192, 194, 197, 198, 200, 201, 202, 203, 204, 205, 206, 207, 208, 209, 210, 212, 215, 218, 219, 220, 221, 222, 225, 226, 227, 228, 229, 230, 231, 235 |
| `src/firebase-bff/suggestion_rules.py` | 45 / 46 | 97.83% | 63 |
| `src/model-deploy/adoption_prediction/predict.py` | 0 / 48 | 0.00% | 3, 4, 5, 7, 8, 9, 11, 12, 15, 16, 17, 18, 19, 20, 21, 23, 24, 27, 28, 31, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 45, 46, 47, 48, 49, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 71, 72 |
| `src/model-deploy/austin_los/__init__.py` | 0 / 0 | 100.00% | none |
| `src/model-deploy/austin_los/archive_task.py` | 0 / 33 | 0.00% | 2, 3, 4, 5, 6, 7, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 23, 24, 25, 26, 28, 29, 30, 31, 32, 35, 38, 39, 40, 43, 44 |
| `src/model-deploy/austin_los/audit_incumbent.py` | 0 / 62 | 0.00% | 6, 7, 8, 9, 10, 11, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 30, 34, 35, 36, 37, 38, 39, 40, 41, 42, 44, 45, 46, 47, 48, 49, 50, 51, 52, 56, 57, 58, 59, 60, 61, 62, 63, 65, 66, 67, 68, 73, 74, 76, 79, 80, 81, 82, 83, 86, 87 |
| `src/model-deploy/austin_los/gke_release.py` | 36 / 73 | 49.32% | 23, 27, 28, 29, 30, 31, 32, 33, 35, 36, 37, 38, 39, 40, 41, 42, 43, 45, 46, 52, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 90 |
| `src/model-deploy/austin_los/historical_reference.py` | 0 / 62 | 0.00% | 2, 3, 4, 5, 6, 7, 9, 10, 12, 13, 14, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 49, 50, 51, 52, 53, 54, 55, 56, 57, 61, 62, 68, 69, 72, 73, 74, 75, 76, 77, 78, 81, 82 |
| `src/model-deploy/austin_los/prediction_schema.py` | 35 / 36 | 97.22% | 37 |
| `src/model-deploy/austin_los/product_outputs.py` | 17 / 17 | 100.00% | none |
| `src/model-deploy/austin_los/provenance.py` | 30 / 32 | 93.75% | 41, 42 |
| `src/model-deploy/austin_los/release.py` | 77 / 131 | 58.78% | 20, 25, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 78, 80, 82, 129, 130, 131, 132, 133, 134, 135, 136, 137, 138, 139, 140, 141, 142, 143, 144, 145, 146, 147, 148, 149, 150, 151, 152, 153, 154, 155, 156, 157, 162, 166 |
| `src/model-deploy/austin_los/scripts/predict_sample.py` | 87 / 98 | 88.78% | 32, 34, 37, 41, 56, 58, 65, 97, 119, 162, 166 |
| `src/model-deploy/austin_los/storage.py` | 93 / 113 | 82.30% | 18, 20, 21, 37, 41, 83, 126, 127, 128, 129, 130, 131, 132, 133, 134, 135, 136, 137, 139, 143 |
| `src/model-deploy/breed_identification/__init__.py` | 0 / 0 | 100.00% | none |
| `src/model-deploy/breed_identification/__main__.py` | 0 / 7 | 0.00% | 3, 4, 5, 7, 8, 9, 11 |
| `src/model-deploy/breed_identification/api.py` | 0 / 42 | 0.00% | 3, 5, 6, 7, 8, 10, 11, 12, 14, 15, 17, 18, 19, 22, 23, 24, 25, 26, 27, 30, 33, 34, 35, 39, 40, 41, 42, 43, 44, 45, 46, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59 |
| `src/model-deploy/breed_identification/predict.py` | 0 / 82 | 0.00% | 3, 5, 6, 7, 8, 10, 11, 13, 14, 15, 17, 18, 21, 22, 23, 24, 27, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 65, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77, 81, 82, 83, 84, 85, 87, 89, 90, 91, 92, 93, 94, 95, 96, 108, 109, 110, 111, 112, 113, 114, 117, 123, 126, 127, 128, 129, 130, 131, 132, 133, 134, 135, 136, 138, 139, 140, 141, 142, 143, 144, 145, 148, 149 |
| `src/model-deploy/pawpularity/predict.py` | 0 / 7 | 0.00% | 2, 3, 4, 6, 7, 8, 9 |
| `src/module-api/app.py` | 65 / 65 | 100.00% | none |
| `src/module-api/backends.py` | 36 / 36 | 100.00% | none |

## Functions with gaps

| Module | Function | Status | Missing body lines |
| --- | --- | --- | --- |
| `src/deploy/cloud-run/austin/artifacts.py` | `dvc_blob` | partial | 14 |
| `src/deploy/cloud-run/austin/artifacts.py` | `fetch_dvc_file` | partial | 25, 29, 32 |
| `src/deploy/cloud-run/austin/artifacts.py` | `load_model_pair` | untested | 40, 42, 43, 44, 45, 46, 47, 49, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 65 |
| `src/deploy/cloud-run/austin/artifacts.py` | `read_adoption_model` | partial | 76, 77, 79, 80, 81, 82, 83, 93, 94 |
| `src/deploy/cloud-run/austin/artifacts.py` | `load_adoption_model` | untested | 98, 99, 100, 102, 104, 105, 106, 107, 108, 109, 110, 111, 112, 113 |
| `src/deploy/cloud-run/austin/server.py` | `make_handler` | partial | 45, 49, 53, 59, 62, 66, 67 |
| `src/deploy/cloud-run/austin/server.py` | `make_handler.Handler.do_GET` | partial | 45 |
| `src/deploy/cloud-run/austin/server.py` | `make_handler.Handler.do_POST` | partial | 49, 53, 59, 62, 66, 67 |
| `src/deploy/cloud-run/austin/server.py` | `main` | untested | 121, 122, 123, 125, 126, 127, 128, 129, 130 |
| `src/distributed-inference/furcast_serving/artifacts.py` | `materialize` | partial | 32, 38 |
| `src/distributed-inference/furcast_serving/gateway.py` | `backend_urls` | partial | 40 |
| `src/distributed-inference/furcast_serving/gateway.py` | `create_app` | partial | 51, 73, 78, 79 |
| `src/distributed-inference/furcast_serving/gateway.py` | `create_app.lifespan` | partial | 51 |
| `src/distributed-inference/furcast_serving/gateway.py` | `create_app.forward` | partial | 73, 78, 79 |
| `src/distributed-inference/furcast_serving/http.py` | `RequestMiddleware.__call__` | partial | 62, 65, 70, 84 |
| `src/distributed-inference/furcast_serving/http.py` | `RequestMiddleware.__call__.replay` | partial | 84 |
| `src/distributed-inference/furcast_serving/service.py` | `create_app` | partial | 60, 62, 94 |
| `src/distributed-inference/furcast_serving/service.py` | `create_app.predict` | partial | 60, 62 |
| `src/distributed-inference/furcast_serving/service.py` | `create_from_env` | untested | 99, 101, 102 |
| `src/firebase-bff/app.py` | `doc_key` | partial | 79 |
| `src/firebase-bff/app.py` | `fetch_record` | partial | 86, 87 |
| `src/firebase-bff/app.py` | `photo_data` | partial | 109, 114, 116, 118, 119 |
| `src/firebase-bff/app.py` | `build_app` | partial | 136, 196, 199, 218, 219, 261, 266, 267, 276, 277, 300, 323, 340, 346, 354, 358, 363, 373, 374, 388, 413, 415, 471, 503, 532, 533, 549, 564, 571, 572, 573, 574, 642, 648, 692, 710, 739, 745, 748, 750, 756, 757, 758, 759, 760, 761, 772, 774, 776, 790, 791, 792, 801, 803, 824, 837, 839, 841, 871, 885, 886, 887, 888, 889, 890, 891, 892, 893, 894, 899, 908, 910, 911, 912, 913, 914, 915, 916, 918, 928, 929, 930, 931, 933, 934, 935, 937, 938, 940 |
| `src/firebase-bff/app.py` | `build_app.lifespan` | partial | 136 |
| `src/firebase-bff/app.py` | `build_app.staff` | partial | 196, 199 |
| `src/firebase-bff/app.py` | `build_app.model` | partial | 218, 219 |
| `src/firebase-bff/app.py` | `build_app.refresh_predictions` | partial | 261, 266, 267 |
| `src/firebase-bff/app.py` | `build_app.refresh_predictions.commit` | partial | 261 |
| `src/firebase-bff/app.py` | `build_app.refresh_daily` | partial | 276, 277 |
| `src/firebase-bff/app.py` | `build_app.public_description` | partial | 300 |
| `src/firebase-bff/app.py` | `build_app.all_records` | partial | 323 |
| `src/firebase-bff/app.py` | `build_app.workspaces` | untested | 340 |
| `src/firebase-bff/app.py` | `build_app.invite` | partial | 346 |
| `src/firebase-bff/app.py` | `build_app.accept_invitation` | partial | 354 |
| `src/firebase-bff/app.py` | `build_app.members` | untested | 358 |
| `src/firebase-bff/app.py` | `build_app.remove_member` | partial | 363 |
| `src/firebase-bff/app.py` | `build_app.register` | partial | 373, 374 |
| `src/firebase-bff/app.py` | `build_app.media` | partial | 388 |
| `src/firebase-bff/app.py` | `build_app.animals` | partial | 413, 415 |
| `src/firebase-bff/app.py` | `build_app.list_drafts` | partial | 471 |
| `src/firebase-bff/app.py` | `build_app.save_draft` | partial | 503 |
| `src/firebase-bff/app.py` | `build_app.save_draft.save` | partial | 503 |
| `src/firebase-bff/app.py` | `build_app.delete_draft` | partial | 532, 533 |
| `src/firebase-bff/app.py` | `build_app.delete_draft.remove_photos` | partial | 532, 533 |
| `src/firebase-bff/app.py` | `build_app.upload` | partial | 549, 564, 571, 572, 573, 574 |
| `src/firebase-bff/app.py` | `build_app.upload.change` | partial | 564 |
| `src/firebase-bff/app.py` | `build_app.publish` | partial | 642, 648 |
| `src/firebase-bff/app.py` | `build_app.save_animal` | partial | 692 |
| `src/firebase-bff/app.py` | `build_app.save_animal.commit` | partial | 692 |
| `src/firebase-bff/app.py` | `build_app.update` | partial | 710, 739, 745, 748, 750, 756, 757, 758, 759, 760, 761 |
| `src/firebase-bff/app.py` | `build_app.replace_photo` | partial | 772, 774, 776, 790, 791, 792 |
| `src/firebase-bff/app.py` | `build_app.delete_animal_photo` | partial | 801, 803 |
| `src/firebase-bff/app.py` | `build_app.suggest` | partial | 824 |
| `src/firebase-bff/app.py` | `build_app.resolve` | partial | 837, 839, 841 |
| `src/firebase-bff/app.py` | `build_app.catalog` | untested | 871 |
| `src/firebase-bff/app.py` | `build_app.service_health` | untested | 885, 886, 887, 888, 889, 890, 891, 892, 893, 894, 899 |
| `src/firebase-bff/app.py` | `build_app.service_health.status` | untested | 894 |
| `src/firebase-bff/app.py` | `build_app.distribution` | untested | 908, 910, 911, 912, 913, 914, 915, 916, 918 |
| `src/firebase-bff/app.py` | `build_app.distribution.hist` | untested | 911, 912, 913, 914, 915, 916 |
| `src/firebase-bff/app.py` | `build_app.feedback` | untested | 928, 929, 930, 931, 933, 934, 935, 937, 938, 940 |
| `src/firebase-bff/backfill_photo_scores.py` | `gateway_predict` | untested | 28, 29, 30, 31, 32, 33, 34, 35 |
| `src/firebase-bff/backfill_photo_scores.py` | `gateway_predict.predict` | untested | 29, 30, 31, 32, 33, 34 |
| `src/firebase-bff/backfill_photo_scores.py` | `backfill` | partial | 45, 64, 70, 77 |
| `src/firebase-bff/backfill_photo_scores.py` | `backfill.commit` | partial | 70, 77 |
| `src/firebase-bff/backfill_photo_scores.py` | `main` | untested | 87, 88, 89, 90, 92, 94, 95, 96 |
| `src/firebase-bff/llm_text.py` | `_provider_result` | untested | 38, 39, 40, 43, 44, 45, 46, 47, 48, 51, 52, 53, 54, 55 |
| `src/firebase-bff/llm_text.py` | `_provider_result.bounded_auth_request` | untested | 46, 47 |
| `src/firebase-bff/llm_text.py` | `_sentences` | partial | 129 |
| `src/firebase-bff/llm_text.py` | `_recorded_medication` | partial | 154 |
| `src/firebase-bff/llm_text.py` | `_compose` | partial | 296 |
| `src/firebase-bff/llm_text.py` | `_label` | partial | 314 |
| `src/firebase-bff/llm_text.py` | `draft_description` | partial | 332, 338 |
| `src/firebase-bff/smoke_staff_text.py` | `main` | untested | 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 20, 21 |
| `src/firebase-bff/store.py` | `FirebaseStore.organization` | untested | 53 |
| `src/firebase-bff/store.py` | `FirebaseStore.memberships` | untested | 56 |
| `src/firebase-bff/store.py` | `FirebaseStore.invite` | untested | 59, 60, 61, 62, 64 |
| `src/firebase-bff/store.py` | `FirebaseStore.accept_invite` | untested | 67, 68, 69, 70, 71, 72, 73, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 88, 89, 90, 91, 92, 94 |
| `src/firebase-bff/store.py` | `FirebaseStore.accept_invite.accept` | untested | 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 88, 89, 90, 91, 92 |
| `src/firebase-bff/store.py` | `FirebaseStore.members` | untested | 97, 98 |
| `src/firebase-bff/store.py` | `FirebaseStore.remove_member` | untested | 101, 102, 104, 105, 106, 107, 108, 109, 111 |
| `src/firebase-bff/store.py` | `FirebaseStore.remove_member.remove` | untested | 106, 107, 108, 109 |
| `src/firebase-bff/store.py` | `FirebaseStore.register` | untested | 114, 116, 117, 118, 119, 120 |
| `src/firebase-bff/store.py` | `FirebaseStore.staff` | partial | 130, 131, 132, 133, 134, 136, 137, 138, 139, 140, 141, 142, 143, 145 |
| `src/firebase-bff/store.py` | `FirebaseStore.workspaces` | untested | 148, 149, 150, 151, 152, 153, 154, 155, 156 |
| `src/firebase-bff/store.py` | `FirebaseStore.scoped` | untested | 159, 160, 161 |
| `src/firebase-bff/store.py` | `FirebaseStore.scopes` | untested | 165, 166 |
| `src/firebase-bff/store.py` | `FirebaseStore.ref` | untested | 169 |
| `src/firebase-bff/store.py` | `FirebaseStore.get` | untested | 172 |
| `src/firebase-bff/store.py` | `FirebaseStore.list` | untested | 175 |
| `src/firebase-bff/store.py` | `FirebaseStore.list_drafts` | untested | 178, 179 |
| `src/firebase-bff/store.py` | `FirebaseStore.create` | untested | 182 |
| `src/firebase-bff/store.py` | `FirebaseStore.mutate` | untested | 185, 187, 188, 189, 190, 191, 192, 194 |
| `src/firebase-bff/store.py` | `FirebaseStore.mutate.update` | untested | 189, 190, 191, 192 |
| `src/firebase-bff/store.py` | `FirebaseStore.publish` | untested | 197, 198, 200, 201, 202, 203, 204, 205, 206, 207, 208, 209, 210, 212 |
| `src/firebase-bff/store.py` | `FirebaseStore.publish.commit` | untested | 202, 203, 204, 205, 206, 207, 208, 209, 210 |
| `src/firebase-bff/store.py` | `FirebaseStore.add_photo` | untested | 215 |
| `src/firebase-bff/store.py` | `FirebaseStore.remove_photo` | untested | 218, 219, 220, 221, 222 |
| `src/firebase-bff/store.py` | `FirebaseStore.photo` | untested | 225, 226, 227, 228, 229, 230, 231 |
| `src/firebase-bff/store.py` | `upstream_auth_error` | untested | 235 |
| `src/firebase-bff/suggestion_rules.py` | `condition` | partial | 63 |
| `src/model-deploy/adoption_prediction/predict.py` | `main` | untested | 16, 17, 18, 19, 20, 21, 23, 24 |
| `src/model-deploy/adoption_prediction/predict.py` | `PreparedPredictor.__init__` | untested | 35, 36, 37, 38, 39, 40, 41, 42, 43 |
| `src/model-deploy/adoption_prediction/predict.py` | `PreparedPredictor.load_split` | untested | 46, 47, 48, 49 |
| `src/model-deploy/adoption_prediction/predict.py` | `PreparedPredictor.predict` | untested | 52, 53, 54, 55, 56, 57, 58, 59, 60, 61 |
| `src/model-deploy/austin_los/archive_task.py` | `main` | untested | 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 23, 24, 25, 26, 28, 29, 30, 31, 32, 35, 38, 39, 40 |
| `src/model-deploy/austin_los/audit_incumbent.py` | `audit` | untested | 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 30, 34, 35, 36, 37, 38, 39, 40, 41, 42, 44, 45, 46, 47, 48, 49, 50, 51, 52, 56, 57, 58, 59, 60, 61, 62, 63, 65, 66, 67, 68, 73, 74, 76 |
| `src/model-deploy/austin_los/audit_incumbent.py` | `audit.fetch` | untested | 36, 37, 38, 39, 40, 41, 42, 44 |
| `src/model-deploy/austin_los/audit_incumbent.py` | `main` | untested | 80, 81, 82, 83 |
| `src/model-deploy/austin_los/gke_release.py` | `require_eligible` | partial | 23 |
| `src/model-deploy/austin_los/gke_release.py` | `stage` | untested | 27, 28, 29, 30, 31, 32, 33, 35, 36, 37, 38, 39, 40, 41, 42, 43, 45, 46 |
| `src/model-deploy/austin_los/gke_release.py` | `target` | partial | 52 |
| `src/model-deploy/austin_los/gke_release.py` | `main` | untested | 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86 |
| `src/model-deploy/austin_los/historical_reference.py` | `package` | untested | 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 49, 50, 51, 52, 53, 54, 55, 56, 57, 61, 62, 68, 69 |
| `src/model-deploy/austin_los/historical_reference.py` | `main` | untested | 73, 74, 75, 76, 77, 78 |
| `src/model-deploy/austin_los/prediction_schema.py` | `RemainingStay.check_window` | partial | 37 |
| `src/model-deploy/austin_los/provenance.py` | `capture` | partial | 41, 42 |
| `src/model-deploy/austin_los/release.py` | `verify_release` | partial | 20, 25 |
| `src/model-deploy/austin_los/release.py` | `smoke` | untested | 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52 |
| `src/model-deploy/austin_los/release.py` | `evaluate` | partial | 78, 80, 82 |
| `src/model-deploy/austin_los/release.py` | `main` | untested | 129, 130, 131, 132, 133, 134, 135, 136, 137, 138, 139, 140, 141, 142, 143, 144, 145, 146, 147, 148, 149, 150, 151, 152, 153, 154, 155, 156, 157, 162 |
| `src/model-deploy/austin_los/release.py` | `main.before_score` | untested | 155, 156 |
| `src/model-deploy/austin_los/scripts/predict_sample.py` | `load_validation_features` | partial | 32, 34, 37, 41 |
| `src/model-deploy/austin_los/scripts/predict_sample.py` | `predict_validation_sample` | partial | 56, 58, 65 |
| `src/model-deploy/austin_los/scripts/predict_sample.py` | `predict_animals` | partial | 97 |
| `src/model-deploy/austin_los/scripts/predict_sample.py` | `main` | partial | 119 |
| `src/model-deploy/austin_los/scripts/predict_sample.py` | `cli` | untested | 162 |
| `src/model-deploy/austin_los/storage.py` | `location` | partial | 18, 20, 21 |
| `src/model-deploy/austin_los/storage.py` | `inventory` | partial | 37, 41 |
| `src/model-deploy/austin_los/storage.py` | `publish` | partial | 83 |
| `src/model-deploy/austin_los/storage.py` | `main` | untested | 126, 127, 128, 129, 130, 131, 132, 133, 134, 135, 136, 137, 139 |
| `src/model-deploy/breed_identification/api.py` | `lifespan` | untested | 24, 25, 26, 27 |
| `src/model-deploy/breed_identification/api.py` | `health` | untested | 35 |
| `src/model-deploy/breed_identification/api.py` | `predict_breed` | untested | 41, 42, 43, 44, 45, 46 |
| `src/model-deploy/breed_identification/api.py` | `decode_and_predict` | untested | 50, 51, 52, 53, 54, 55, 56, 57, 58, 59 |
| `src/model-deploy/breed_identification/predict.py` | `assess_uncertainty` | untested | 40, 41, 42, 43, 44, 45, 46, 47, 48, 49 |
| `src/model-deploy/breed_identification/predict.py` | `BreedPredictor.__init__` | untested | 69, 70, 71, 72, 73, 74, 75, 76, 77, 81, 82, 83, 84, 85 |
| `src/model-deploy/breed_identification/predict.py` | `BreedPredictor.predict_image` | untested | 89, 90, 91, 92, 93, 94, 95, 96 |
| `src/model-deploy/breed_identification/predict.py` | `BreedPredictor.predict_path` | untested | 109, 110, 111, 112, 113, 114 |
| `src/model-deploy/breed_identification/predict.py` | `predict_top_k` | untested | 123 |
| `src/model-deploy/breed_identification/predict.py` | `main` | untested | 127, 128, 129, 130, 131, 132, 133, 134, 135, 136, 138, 139, 140, 141, 142, 143, 144, 145 |
