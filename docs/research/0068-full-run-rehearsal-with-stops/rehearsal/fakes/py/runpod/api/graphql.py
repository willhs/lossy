from .. import _ask


def run_graphql_query(_query):
    return {"data": {"myself": {"clientBalance": _ask("balance")}}}
