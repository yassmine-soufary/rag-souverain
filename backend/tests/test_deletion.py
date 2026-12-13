import pytest
from unittest.mock import patch

from app.services.document_service import delete_owned_document


def test_owner_can_delete_document():

    with patch(
        "app.services.document_service.get_document_metadata",
        return_value={
            "owner_id": "admin",
            "document_id": "doc1"
        }
    ), patch(
        "app.services.document_service.client.remove_object"
    ) as mock_delete:

        result = delete_owned_document("doc1", "admin")

        assert result is True
        mock_delete.assert_called_once()


def test_other_user_cannot_delete_document():

    with patch(
        "app.services.document_service.get_document_metadata",
        return_value={
            "owner_id": "admin",
            "document_id": "doc1"
        }
    ), patch(
        "app.services.document_service.client.remove_object"
    ) as mock_delete:

        result = delete_owned_document("doc1", "user1")

        assert result is False
        mock_delete.assert_not_called()


def test_empty_document_id():

    with pytest.raises(ValueError):
        delete_owned_document("", "admin")
