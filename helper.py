from markupsafe import escape

# Filepart
UPLOAD_FOLDER = 'upload'

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}
ALLOWED_EXTENSIONS_BERICHT = {'doc', 'docx', 'pdf'}

def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def allowed_file_bericht(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS_BERICHT

def escape_html(text):
    return str(escape(text or ''))


# ---------------------------------------------------------------------------
# Prüfung hochgeladener Berichte (PDF/Word)
# ---------------------------------------------------------------------------
# Die Dateien werden an andere Schüler:innen verteilt. Darum: Inhalt muss zur Endung passen,
# und aktive Inhalte (Makros, JavaScript, eingebettete Programme) werden abgelehnt.
# Das ist eine Plausibilitätsprüfung, kein Virenscanner.

import re
import zipfile
import zlib

DOC_REJECT = "Die Datei wurde nicht angenommen: %s Bitte als einfaches PDF speichern und nochmals hochladen."

_PDF_ACTIVE = re.compile(rb'/(JavaScript|JS|Launch|EmbeddedFiles?|RichMedia|XFA|SubmitForm|ImportData|GoToE)(?![A-Za-z])')
_PDF_HEX = re.compile(rb'#([0-9A-Fa-f]{2})')
_PDF_STREAM = re.compile(rb'stream\r?\n(.*?)endstream', re.S)
_PDF_OBJSTM = re.compile(rb'/Type\s*/ObjStm')
_DOCX_MAX_UNPACKED = 300 * 1024 * 1024
_DOCX_SAFE_EMBEDDINGS = ('.xlsx', '.docx', '.pptx', '.png', '.jpg', '.jpeg', '.gif', '.emf', '.wmf')
_RELATIONSHIP = re.compile(rb'<relationship\b[^>]*>')
_RISKY_REL = re.compile(rb'relationships/(attachedtemplate|oleobject|frame|subdocument|package)"')
_LOCAL_TARGET = re.compile(rb'target="file:///[a-z]:[\\/]')  # lokale Vorlage, z. B. file:///C:/Users/.../Normal.dotx
_OLE_MAGIC = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'


def _pdf_problem(data):
    if not data.lstrip()[:5] == b'%PDF-':
        return "Der Inhalt ist kein PDF."
    # Aktionen und Skripte stehen in den Objekt-Dictionaries: ausserhalb der Streams oder gepackt in
    # Objekt-Streams (/ObjStm). Bild- und Schrift-Streams werden nicht durchsucht (Zufallstreffer in Binärdaten).
    chunks = [_PDF_STREAM.sub(b'stream endstream', data)]
    budget = 100 * 1024 * 1024  # entpackt höchstens 100 MB (Schutz vor "Zip-Bomben")
    last = 0
    for m in _PDF_STREAM.finditer(data):
        header = data[max(last, m.start() - 2000):m.start()]
        last = m.end()
        if not _PDF_OBJSTM.search(header):
            continue
        try:
            out = zlib.decompressobj().decompress(m.group(1), budget)
        except zlib.error:
            return "Das PDF ist ungewöhnlich aufgebaut."
        budget -= len(out)
        if budget <= 0:
            return "Das PDF ist ungewöhnlich aufgebaut."
        chunks.append(out)
    for chunk in chunks:
        if _PDF_ACTIVE.search(_PDF_HEX.sub(lambda h: bytes([int(h.group(1), 16)]), chunk)):
            return "Das PDF enthält aktive Inhalte (Skripte, Programme oder eingebettete Dateien)."
    return None


def _docx_problem(path):
    try:
        with zipfile.ZipFile(path) as z:
            infos = z.infolist()
            names = [i.filename.lower() for i in infos]
            if 'word/document.xml' not in names:
                return "Der Inhalt ist kein Word-Dokument (DOCX)."
            if sum(i.file_size for i in infos) > _DOCX_MAX_UNPACKED:
                return "Das Dokument ist ungewöhnlich aufgebaut."
            if any('vbaproject' in n or n.startswith('word/activex/') or
                   (n.startswith('word/embeddings/') and not n.endswith(_DOCX_SAFE_EMBEDDINGS)) for n in names):
                return "Das Dokument enthält Makros oder eingebettete Programme."
            if 'macroenabled' in z.read('[Content_Types].xml').decode('utf-8', 'replace').lower():
                return "Das Dokument enthält Makros."
            # Verweise auf externe Vorlagen/Objekte (werden beim Öffnen aus dem Internet nachgeladen)
            for info in infos:
                if not info.filename.lower().endswith('.rels'):
                    continue
                for rel in _RELATIONSHIP.findall(z.read(info).lower()):
                    if b'targetmode="external"' in rel and _RISKY_REL.search(rel) and not _LOCAL_TARGET.search(rel):
                        return "Das Dokument lädt Inhalte aus dem Internet nach."
    except (zipfile.BadZipFile, KeyError, OSError):
        return "Der Inhalt ist kein Word-Dokument (DOCX)."
    return None


def _doc_problem(data):
    if not data.startswith(_OLE_MAGIC):
        return "Der Inhalt ist kein Word-Dokument (DOC)."
    for marker in ('Macros', '_VBA_PROJECT'):
        if marker.encode('utf-16-le') in data:
            return "Das Dokument enthält Makros."
    return None


def check_document(path):
    """Prüft eine gespeicherte Berichtsdatei. Gibt None zurück, wenn sie in Ordnung ist, sonst eine Fehlermeldung."""
    ext = path.rsplit('.', 1)[-1].lower()
    if ext == 'docx':
        problem = _docx_problem(path)
    else:
        with open(path, 'rb') as f:
            data = f.read()
        problem = _pdf_problem(data) if ext == 'pdf' else _doc_problem(data) if ext == 'doc' else "Dateityp nicht erlaubt."
    return DOC_REJECT % problem if problem else None
