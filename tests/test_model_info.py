from app.main import model_info


class _ScalarResult:
    def __init__(self, value):
        self.value = value

    def scalar_one(self):
        return self.value


class _FakeDB:
    def execute(self, statement):
        sql = str(statement)
        return _ScalarResult(1200 if "FROM movies" in sql else 8400)


def test_model_info_reports_live_catalog_counts():
    result = model_info(_FakeDB())
    assert result["algorithm"] == "item-item collaborative filtering"
    assert result["catalog"] == {"movies": 1200, "similarity_edges": 8400}
    assert result["serving_strategy"].startswith("precomputed")
