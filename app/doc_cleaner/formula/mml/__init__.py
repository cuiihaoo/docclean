from pathlib import Path

from lxml import etree as ET

transform = None

_xslt_filename = Path(__file__).parent / "xsl/mmltex.xsl"


def mml2tex(mml_xml):
    tree = ET.fromstring(mml_xml)
    global transform
    if not transform:
        transform = ET.XSLT(ET.parse(str(_xslt_filename)))
    return str(transform(tree))
