"""Create explicitly synthetic prepared inputs to test container orchestration only."""
import argparse
import io
from pathlib import Path
import tarfile
import zipfile

import numpy as np
import pandas as pd
from PIL import Image
from scipy.sparse import csr_matrix, save_npz


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args(); a.out.mkdir(parents=True, exist_ok=False)
    (a.out/'SYNTHETIC_ONLY.txt').write_text('Synthetic fixture. Not real datasets or accuracy evidence.\n')
    prepared = a.out/'prepared'; prepared.mkdir()
    guards = []
    with tarfile.open(a.out/'oxford_images.tar.gz', 'w:gz') as tar, zipfile.ZipFile(prepared/'Stanford_Dogs_224_Preprocessed.zip', 'w') as z:
        for task, folder in [('oxford', 'oxford'), ('stanford', 'stanford_dogs')]:
            dest = prepared/folder; dest.mkdir(); rows = []
            for split in ('train', 'validation', 'test'):
                for label, color in enumerate(('red', 'blue')):
                    image_id = f'{task}-{split}-{label}'
                    member = f'images/{image_id}.jpg'
                    buf = io.BytesIO(); Image.new('RGB', (24, 24), color).save(buf, 'JPEG')
                    raw = buf.getvalue()
                    if task == 'oxford':
                        info = tarfile.TarInfo(member); info.size = len(raw); tar.addfile(info, io.BytesIO(raw))
                    else:
                        z.writestr(member, raw)
                    rows.append(dict(image_id=image_id, archive_member=member, prepared_member=member,
                                     class_id=label+1, clean_split=split))
                    guards.append(dict(key=task+':'+image_id, clean_split=split))
            pd.DataFrame(rows).to_csv(dest/'image_splits.csv', index=False)
    pd.DataFrame(guards).to_csv(prepared/'stanford_dogs/joint_duplicate_split_guard.csv', index=False)
    for task, folder in [('adoption', 'petfinder_adoption'), ('legacy', 'austin_legacy_arrays'), ('current', 'austin_current_arrays')]:
        dest = prepared/folder; dest.mkdir()
        for split in ('train', 'validation', 'test'):
            save_npz(dest/f'X_{split}.npz', csr_matrix(np.array([[0.,1.], [1.,0.], [0.,2.], [2.,0.]])))
            labels = dict(matrix_row=list(range(4)))
            if task == 'adoption':
                labels.update(PetID=[f'{split}-{i}' for i in range(4)], AdoptionSpeed=[0,1,0,1])
            else:
                labels.update(animal_id=[f'{split}-{i}' for i in range(4)])
                if task == 'legacy':
                    labels.update(long_stay_30d=[0,1,0,1])
                else:
                    labels.update(time=[5,40,10,50], event_type=[1,0,2,1])
            pd.DataFrame(labels).to_csv(dest/f'labels_{split}.csv', index=False)
    print(a.out.resolve())


if __name__ == '__main__':
    main()
