"""Export a review-only batch to the frontend; do not publish raw HTML or config."""
import argparse
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def export(input_path, output):
    batch = json.loads(input_path.read_text(encoding='utf-8'))
    output.mkdir(parents=True, exist_ok=True)
    result = {
        'batch': {key: batch['batch'][key] for key in ('id', 'collected_at', 'collector', 'review')},
        'people': batch['people'],
        'failures': batch['failures'],
    }
    # Only referenced raster evidence is served; raw scraped pages can contain scripts.
    evidence = output / 'evidence'
    evidence.mkdir(exist_ok=True)
    referenced = set()
    for person in result['people']:
        for proofs in person.get('evidence', {}).values():
            for proof in proofs:
                referenced.update(proof.get('image_artifacts', []))
                referenced.update(note['artifact'] for note in proof.get('recognition', []) if note.get('artifact'))
    for name in referenced:
        relative = Path(name)
        if relative.parent != Path('evidence') or relative.suffix.lower() not in ('.png', '.jpg', '.jpeg', '.gif', '.webp'):
            continue
        source = input_path.parent / relative
        shutil.copy2(source, evidence / relative.name)
    (output / 'candidates.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print('Exported %s review candidates to %s' % (len(result['people']), output))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=ROOT / 'collection_output/pilot/candidates.json')
    parser.add_argument('--output', type=Path, default=ROOT / 'frontend/public/pilot')
    args = parser.parse_args()
    export(args.input, args.output)
