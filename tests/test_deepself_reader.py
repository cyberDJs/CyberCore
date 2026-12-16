import pytest

from cybercore.mcp.deepself_reader import DeepSelfReader, PERSONAL


def test_disabled_and_other_identities():
    def forbidden(*args):
        pytest.fail("upstream must not be called")

    with pytest.raises(PermissionError):
        DeepSelfReader(project_ids=frozenset({2}), call=forbidden).list_tasks(
            trusted_identity=PERSONAL
        )
    reader = DeepSelfReader(project_ids=frozenset({2}), call=forbidden, enabled=True)
    for identity in ("chatgpt:johnny-work", "chatgpt:johnny-mod", "chatgpt:eimy", ""):
        with pytest.raises(PermissionError):
            reader.list_tasks(trusted_identity=identity)


def test_fixed_read_and_minimized_output():
    def upstream(name, args):
        assert name == "tasks_list"
        assert args["filter"] == "done = false && project_id in 2"
        return {
            "items": [
                {"id": 1, "project_id": 2, "title": "Synthetic", "description": "not returned"}
            ],
            "total": 1,
        }

    reader = DeepSelfReader(project_ids=frozenset({2}), call=upstream, enabled=True)
    assert reader.list_tasks(trusted_identity=PERSONAL) == {
        "items": [{"id": 1, "project_id": 2, "title": "Synthetic"}],
        "total": 1,
    }


@pytest.mark.parametrize("item", [{"project_id": 4}, {"project_id": True}, {}, None])
def test_reject_out_of_scope(item):
    reader = DeepSelfReader(
        project_ids=frozenset({2}), enabled=True, call=lambda *_: {"items": [item]}
    )
    with pytest.raises(PermissionError):
        reader.list_tasks(trusted_identity=PERSONAL)


@pytest.mark.parametrize("ids", [frozenset(), frozenset({0}), frozenset({True})])
def test_reject_invalid_configuration(ids):
    with pytest.raises(ValueError):
        DeepSelfReader(project_ids=ids, call=lambda *_: {})


def test_invalid_upstream():
    reader = DeepSelfReader(
        project_ids=frozenset({2}), enabled=True, call=lambda *_: {"items": None}
    )
    with pytest.raises(RuntimeError):
        reader.list_tasks(trusted_identity=PERSONAL)
