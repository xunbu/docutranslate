"""PPTX 形状遍历的健壮性：不可识别形状不能让整份翻译中断。"""

from docutranslate.translator.ai_translator.pptx_translator import PPTXTranslator


class _TextFrame:
    pass


class _UnrecognizedShape:
    """自定义几何/OLE/旧艺术字：shape_type 会抛 NotImplementedError。"""

    @property
    def shape_type(self):
        raise NotImplementedError("Shape instance of unrecognized shape type")

    has_table = False
    has_text_frame = True

    def __init__(self):
        self.text_frame = _TextFrame()


class _GroupShape:
    def __init__(self, children):
        self.shapes = children
        self.has_table = False
        self.has_text_frame = False


def _translator_with_recorder():
    translator = object.__new__(PPTXTranslator)
    seen = []
    translator._process_text_frame = lambda tf, elements, texts: seen.append(tf)
    return translator, seen


def test_unrecognized_shape_does_not_raise():
    translator, seen = _translator_with_recorder()
    translator._process_shape(_UnrecognizedShape(), [], [])
    assert len(seen) == 1


def test_group_with_unrecognized_children_is_walked():
    translator, seen = _translator_with_recorder()
    translator._process_shape(_GroupShape([_UnrecognizedShape(), _UnrecognizedShape()]), [], [])
    assert len(seen) == 2
