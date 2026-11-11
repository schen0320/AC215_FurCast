# Austin predeployment verification

The Linux AMD64 image was built in Google Cloud Shell from the Austin source and
lockfile in FurCast `milestone2` commit `5b957962138e17f7b745d518da944a98d2f11055`
with the deployment adapter in this directory. Both GCS artifacts were recovered
using that commit's DVC pointers. The model and preprocessor passed the MD5 checks.

| Check | Observed result |
| --- | --- |
| `GET /health` | `{"status":"ready"}` |
| `POST /predict` | `furcast-cloud-run-smoke`, horizon 30 days |
| Adoption probability within 30 days | `0.23708243262201018` |
| Median estimated remaining time until any exit | `47` days |
| Local image ID | `sha256:816f0a1978f3ad2d573723891a7bca736ec71b5f3b3ff40e786641d2797710c5` |

The test used the synthetic input in [`sample_request.json`](sample_request.json)
and the real Austin model. Four separate HTTP and DVC unit tests passed on the
MS3 base branch. The Austin inference code and DVC pointers match the verified
snapshot. The MS3 branch adds training dependencies to its `uv.lock`, so build
the branch's image and repeat the container check before releasing it.

The tested image archive is in the Cloud Shell home directory at
`~/furcast-austin-ms3-20261108/furcast-austin-los-ms3-20261108.tar.gz`.
The archive is 352,848,140 bytes. Restore it with
`docker image load -i ~/furcast-austin-ms3-20261108/furcast-austin-los-ms3-20261108.tar.gz`.

Deployment and live HTTPS verification are pending confirmation of a zero-charge
billing arrangement. Capture the deployed response and its Cloud Logging entry
after release for the MS3 submission.
