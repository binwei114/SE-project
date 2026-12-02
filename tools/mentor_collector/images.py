"""Restore only relevant images, retaining both pixels and model uncertainty."""
import hashlib
import re
from urllib.parse import urljoin


def restore_images(soup, evidence, *, fetcher, output, model, failures, selector=None, transcriptions=None):
    artifacts, notes = list(evidence.get('image_artifacts', [])), list(evidence.get('recognition', []))
    images = soup.select(selector) if selector else soup.find_all('img')
    for image in images:
        context = image.parent.get_text('', strip=True)
        alt = image.get('alt', '').strip()
        if not selector and not re.search(r'邮箱|邮件|email|e-mail|招生|招收|recruit|@', context + ' ' + alt + ' ' + str(image.get('src', '')), re.I):
            continue
        if alt and (re.fullmatch(r'[@.\w+-]+', alt) or re.search(r'招生|招收', alt)):
            image.replace_with(alt)
            notes.append({'method': 'html_alt', 'text': alt, 'image_url': urljoin(evidence['url'], image.get('src', ''))})
            continue
        image_url = urljoin(evidence['url'], image.get('src', ''))
        note = {'image_url': image_url, 'method': 'model', 'status': 'needs_review'}
        notes.append(note)
        try:
            response = fetcher(image_url)
            mime = response.get('content_type', '').split(';')[0]
            if mime not in ('image/png', 'image/jpeg', 'image/webp', 'image/gif'):
                raise ValueError('unsupported_image_format')
            artifact = 'evidence/' + hashlib.sha256(response['body']).hexdigest() + '.' + mime.split('/')[1]
            (output / artifact).write_bytes(response['body'])
            artifacts.append(artifact)
            note['artifact'] = artifact
            digest = hashlib.sha256(response['body']).hexdigest()
            reference = (transcriptions or {}).get(digest)
            if reference and reference.get('reference_url') == image_url and isinstance(reference.get('text'), str) and reference['text']:
                note.update(method='reference_glyph', text=reference['text'], uncertain=False,
                            sha256=digest, basis=reference.get('basis', ''), reference_url=reference['reference_url'])
                image.replace_with(reference['text'])
                continue
            if model is None:
                raise ValueError('model_not_configured')
            result = model.recognize(response['body'], mime, context)
            note.update(result)
            if result['uncertain']:
                image.replace_with('[图片内容待核实]')
            else:
                image.replace_with(result['text'])
        except Exception as error:
            note['error_type'] = type(error).__name__
            failures.append({'url': image_url, 'status': 'recognition_failed', 'action': 'manual_review',
                             'error_type': type(error).__name__})
            image.replace_with('[图片内容待核实]')
    return dict(evidence, image_artifacts=artifacts, recognition=notes)
