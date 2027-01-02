from pytest import raises
from trilium_client.models.attribute import Attribute as EtapiAttributeModel

from trilium_alchemy import *
from trilium_alchemy.core.attribute import BaseAttribute


def test_unassigned(session: Session):
    """
    Attribute which isn't assigned to a note or target yet.
    """
    label = Label("label1", session=session)
    with raises(ValueError, match="has not been assigned to a note"):
        _ = label.note

    relation = Relation("relation1", session=session)
    assert relation.target_raw is None

    relation.target = session.root
    assert relation.target_raw is session.root


def test_invalid_type(session: Session, note: Note):
    model = EtapiAttributeModel.model_construct(
        attribute_id="attribute1", type="invalid", name="name1", value=""
    )
    with raises(Exception, match="Unexpected attribute type: invalid"):
        BaseAttribute._from_model(model, session=session, owning_note=note)
