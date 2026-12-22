def expr(s):
    return "$" + "{" + s + "}"


def ref(kind, key="main", attr="id"):
    return expr(f"aws_{kind}.{key}.{attr}")
