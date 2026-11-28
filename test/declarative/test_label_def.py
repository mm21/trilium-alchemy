from pytest import raises

from trilium_alchemy import BaseDeclarativeNote, Label, Session, label_def


@label_def("text")
@label_def("notes", value_type="multiline")
@label_def("count", value_type="number")
@label_def("price", value_type="number", precision=2)
@label_def("weight", value_type="number", precision=0)
class LabelDefNote(BaseDeclarativeNote):
    pass


def test_label_def(session: Session):
    note = LabelDefNote(session=session)

    values = {a.name: a.value for a in note.attributes.owned if isinstance(a, Label)}
    assert values == {
        "label:text": "promoted,single,text",
        "label:notes": "promoted,single,textarea",
        "label:count": "promoted,single,number",
        "label:price": "promoted,single,number,precision=2",
        "label:weight": "promoted,single,number,precision=0",
    }


def test_label_def_precision_invalid():
    with raises(ValueError):
        label_def("text", value_type="text", precision=2)  # type: ignore[call-overload]
