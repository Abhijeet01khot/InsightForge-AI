import pytest

from app.services.validation_service import validated_interpretation


@pytest.mark.parametrize("raw", [
    '{"findings":[0,0]}', '{"findings":[-1]}', '{"findings":[1]}',
    '{"findings":[true]}', '{"findings":["0"]}', '{"findings":[]}',
    '{"findings":[0],"claim":"Revenue rose 25%"}', 'Revenue rose 25%',
])
def test_rejects_unsupported_model_output(raw):
    with pytest.raises(ValueError):
        validated_interpretation(raw, ["Revenue totaled 100."])


def test_preserves_selected_evidence():
    assert validated_interpretation('{"findings":[1,0]}', ["First.", "Second."]) == "Second.\n\nFirst."


def test_provider_contract_renders_only_referenced_claims(monkeypatch):
    from app.services import gemini_service

    def respond(prompt, config):
        assert "Revenue totaled 100." in prompt
        assert config["response_mime_type"] == "application/json"
        return '{"findings":[1]}'

    monkeypatch.setattr(gemini_service, "generate_ai_response", respond)
    analysis = {"row_count": 3, "column_count": 2, "insights": [{"description": "Revenue totaled 100."}]}
    assert gemini_service.generate_insights_interpretation(analysis) == "Revenue totaled 100."
