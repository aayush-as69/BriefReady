"""Turn an uploaded file into plain text, in memory, without trusting the browser.

Supported: plain text (.txt, .md), e-mail (.eml) and Word (.docx). The type is
decided from the bytes themselves; the extension must agree with them, and the
browser's MIME type is ignored. Nothing is written to disk, the file name is only
echoed back for display, and the text is returned for the user to review before
any analysis runs. E-mail headers (addresses, routing) are dropped: only the
subject and the plain-text body are kept.
"""
import email
import email.policy
import io
import re
import unicodedata
import zipfile
from html.parser import HTMLParser
from xml.etree import ElementTree

MAX_FILE_BYTES = 1_000_000          # uploaded file size
MAX_DOCX_XML_BYTES = 5_000_000      # uncompressed document.xml (zip-bomb guard)
MAX_ZIP_ENTRIES = 2_000

TEXT_EXTENSIONS = {".txt", ".md", ".text", ".markdown"}
SUPPORTED = ".txt, .md, .eml or .docx"

_BINARY_MAGIC = [
    (b"%PDF", "PDF files are not supported yet. Open the PDF, copy the client's text and paste it instead."),
    (b"\x89PNG", "Images cannot be read. Paste the client's text instead."),
    (b"\xff\xd8\xff", "Images cannot be read. Paste the client's text instead."),
    (b"GIF8", "Images cannot be read. Paste the client's text instead."),
    (b"MZ", "Programs cannot be uploaded."),
    (b"\x7fELF", "Programs cannot be uploaded."),
    (b"\xd0\xcf\x11\xe0", "Old Word (.doc) files are not supported. Save the file as .docx or .txt, or paste the text."),
    (b"{\\rtf", "RTF files are not supported. Save the file as .docx or .txt, or paste the text."),
]
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class FileError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


def safe_display_name(name):
    """The last path component, without control characters, at most 120 characters. Display only."""
    name = str(name or "").replace("\\", "/").split("/")[-1]
    name = "".join(ch for ch in name if unicodedata.category(ch)[0] != "C").strip().lstrip(".")
    return name[:120] or "upload"


def _extension(name):
    m = re.search(r"(\.[A-Za-z0-9]{1,10})$", name)
    return m.group(1).lower() if m else ""


def _decode_text(raw):
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    elif raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return raw.decode("utf-16")
        except UnicodeDecodeError:
            raise FileError(400, "The file says it is UTF-16 text but could not be read. Save it as UTF-8 and try again.")
    if b"\x00" in raw[:4096]:
        raise FileError(415, "This does not look like a text file. Upload a %s file, or paste the text." % SUPPORTED)
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        raise FileError(400, "The file is not valid UTF-8 text, so it could not be read safely. Save it as UTF-8 "
                             "(most editors offer this under “Save as”) or paste the text.")


class _HTMLText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self._skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "head"):
            self._skip += 1
        elif tag in ("br", "p", "div", "li", "tr", "h1", "h2", "h3"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "head") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def _from_eml(raw):
    try:
        msg = email.message_from_bytes(raw, policy=email.policy.default)
    except Exception:
        raise FileError(400, "The e-mail file could not be read. Paste the message text instead.")
    if not msg.keys():
        raise FileError(400, "This does not look like an e-mail (.eml) file. Paste the message text instead.")
    body = msg.get_body(preferencelist=("plain", "html"))
    if body is None:
        raise FileError(400, "The e-mail has no readable text body. Paste the message text instead.")
    try:
        content = body.get_content()
    except Exception:
        raise FileError(400, "The e-mail text uses an encoding that could not be read. Paste the message text instead.")
    if body.get_content_type() == "text/html":
        parser = _HTMLText()
        parser.feed(content)
        content = "".join(parser.parts)
    subject = str(msg.get("subject") or "").strip()
    return ("Subject: %s\n\n%s" % (subject, content)) if subject else content


def _from_docx(raw):
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
        infos = zf.infolist()
    except (zipfile.BadZipFile, ValueError):
        raise FileError(400, "The Word file is damaged or not a real .docx file.")
    if len(infos) > MAX_ZIP_ENTRIES:
        raise FileError(400, "The Word file has an unexpected structure and was not opened.")
    doc = next((i for i in infos if i.filename == "word/document.xml"), None)
    if doc is None:
        raise FileError(415, "This zip file is not a Word document. Upload a %s file, or paste the text." % SUPPORTED)
    if doc.file_size > MAX_DOCX_XML_BYTES:
        raise FileError(413, "The Word document is too large to read. Paste the relevant part of the text instead.")
    try:
        with zf.open(doc) as fh:
            xml = fh.read(MAX_DOCX_XML_BYTES + 1)
    except (zipfile.BadZipFile, RuntimeError, OSError, EOFError):
        raise FileError(400, "The Word file is damaged or password-protected.")
    if len(xml) > MAX_DOCX_XML_BYTES:
        raise FileError(413, "The Word document is too large to read. Paste the relevant part of the text instead.")
    # Word writes document.xml as UTF-8 with no DTD. Requiring UTF-8 first means a DTD cannot hide from the check
    # below in another encoding (UTF-16 spells "<!DOCTYPE" with zero bytes between the letters).
    try:
        xml.decode("utf-8")
    except UnicodeDecodeError:
        raise FileError(400, "The Word document has an unexpected structure and was not opened.")
    if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:
        raise FileError(400, "The Word document has an unexpected structure and was not opened.")
    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError:
        raise FileError(400, "The Word file is damaged and could not be read.")
    paras = []
    for p in root.iter(_W + "p"):
        bits = []
        for node in p.iter():
            if node.tag == _W + "t" and node.text:
                bits.append(node.text)
            elif node.tag == _W + "tab":
                bits.append("\t")
            elif node.tag in (_W + "br", _W + "cr"):
                bits.append("\n")
        paras.append("".join(bits))
    return "\n".join(paras)


def extract_text(filename, raw, max_chars):
    """Return ``{"text", "filename", "kind", "chars"}`` or raise ``FileError``."""
    name = safe_display_name(filename)
    ext = _extension(name)
    if not raw:
        raise FileError(400, "The file is empty.")
    if len(raw) > MAX_FILE_BYTES:
        raise FileError(413, "The file is larger than %d KB. Paste the relevant part of the text instead." % (MAX_FILE_BYTES // 1000))
    for magic, message in _BINARY_MAGIC:
        if raw.startswith(magic):
            raise FileError(415, message)
    if raw.startswith(b"PK\x03\x04"):
        if ext != ".docx":
            raise FileError(415, "The file's contents do not match its name (%s). Upload a %s file." % (ext or "no extension", SUPPORTED))
        kind, text = "docx", _from_docx(raw)
    elif ext == ".docx":
        raise FileError(415, "This is not a real Word (.docx) file. Upload a %s file, or paste the text." % SUPPORTED)
    elif ext == ".eml":
        kind, text = "eml", _from_eml(raw)
    elif ext in TEXT_EXTENSIONS:
        kind, text = "text", _decode_text(raw)
    else:
        raise FileError(415, "Unsupported file type (%s). Upload a %s file, or paste the text." % (ext or "no extension", SUPPORTED))
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        raise FileError(400, "No text was found in the file.")
    if len(text) > max_chars:
        raise FileError(413, "The file contains %d characters; the limit is %d. Paste the relevant part instead." % (len(text), max_chars))
    return {"text": text, "filename": name, "kind": kind, "chars": len(text)}
