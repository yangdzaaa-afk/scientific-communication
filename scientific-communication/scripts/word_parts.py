"""Bounded reads of conventional WordprocessingML parts. No extraction or relationship traversal."""
import re
from xml.etree import ElementTree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
LIMIT = 16 * 1024 * 1024


def xml_part(package, name):
    infos = [i for i in package.infolist() if i.filename == name]
    if len(infos) != 1 or infos[0].file_size > LIMIT:
        raise ValueError(f"Expected one bounded Word part: {name}")
    raw = package.read(infos[0])
    if b"\0" in raw or re.search(br"<!\s*(?:DOCTYPE|ENTITY)\b", raw, re.I):
        raise ValueError("Unsupported Word XML declaration/encoding")
    return ET.fromstring(raw)


def word_body(root):
    bodies = root.findall(W + "body")
    if root.tag != W + "document" or len(bodies) != 1:
        raise ValueError("Missing or ambiguous Word body")
    return root, bodies[0]
