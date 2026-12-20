from smartmeters.spark import get_spark


def test_spark_starts_and_computes():
    spark = get_spark("test")

    assert spark.range(10).selectExpr("sum(id) AS total").first().total == 45
