"""Optional PDF text layer and bounded scanned-page recognition."""
import hashlib

from bs4 import BeautifulSoup


def pdf_content(body, evidence, *, output, model, failures, max_pages=3):
    try:
        import fitz
    except ImportError:
        from .fetch import FetchError
        raise FetchError('pdf_dependency_missing') from None
    soup = BeautifulSoup('<main></main>', 'html.parser')
    proof = dict(evidence, image_artifacts=[], recognition=[])
    with fitz.open(stream=body, filetype='pdf') as document:
        if document.needs_pass:
            from .fetch import FetchError
            raise FetchError('pdf_password_required')
        if len(document) > max_pages:
            failures.append({'url': evidence['url'], 'status': 'pdf_page_limit', 'action': 'manual_review',
                             'total_pages': len(document), 'read_pages': max_pages})
        for index in range(min(len(document), max_pages)):
            page = document[index]
            text = page.get_text(sort=True).strip()
            if not text:
                pixmap = page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5))
                image = pixmap.tobytes('png')
                artifact = 'evidence/' + hashlib.sha256(image).hexdigest() + '.png'
                (output / artifact).write_bytes(image)
                proof['image_artifacts'].append(artifact)
                note = {'page': index + 1, 'artifact': artifact, 'status': 'needs_review'}
                proof['recognition'].append(note)
                try:
                    if model is None:
                        raise ValueError('model_not_configured')
                    recognized = model.recognize(image, 'image/png', '招生附件第 %s 页' % (index + 1))
                    note.update(recognized)
                    if not recognized['uncertain']:
                        text = recognized['text']
                except ValueError:
                    failures.append({'url': evidence['url'], 'page': index + 1,
                                     'status': 'recognition_failed', 'action': 'manual_review'})
            for line in text.splitlines():
                paragraph = soup.new_tag('p')
                paragraph.string = line
                soup.main.append(paragraph)
    return soup, proof
