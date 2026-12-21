"""Decode bounded JSON-stat tables without collapsing missing values into zeros."""

from itertools import product
from numbers import Real


def _lookup(obj, total, name):
    """Return a function i -> raw value, or raise ValueError for bad shapes."""
    if obj is None:
        return lambda i: None
    if isinstance(obj, str) and name == "status":  # one flag for all cells
        return lambda i: obj
    if isinstance(obj, list):
        if len(obj) != total:
            raise ValueError("%s list length %d != %d cells" % (name, len(obj), total))
        return lambda i: obj[i]
    if isinstance(obj, dict):  # sparse: {"idx": v}
        clean = {}
        for k, v in obj.items():
            try:
                i = int(k)
            except (TypeError, ValueError):
                raise ValueError("%s key %r is not an index" % (name, k))
            if not 0 <= i < total:
                raise ValueError("%s index %d out of range" % (name, i))
            clean[i] = v
        return clean.get
    raise ValueError("%s must be list, dict or null" % name)


def _categories(dim_id, size, dims):
    cat = dims.get(dim_id) if isinstance(dims.get(dim_id), dict) else None
    cat = cat.get("category") if cat else None
    if not isinstance(cat, dict):
        raise ValueError("dimension %r has no category" % dim_id)
    index = cat.get("index")
    if index is None and isinstance(cat.get("label"), dict) and len(cat["label"]) == 1:
        index = list(cat["label"])  # single-category shorthand
    if isinstance(index, list):
        order = [str(c) for c in index]
    elif isinstance(index, dict):
        order = [None] * size
        for code, pos in index.items():
            if (
                not isinstance(pos, int)
                or isinstance(pos, bool)
                or not 0 <= pos < size
                or order[pos] is not None
            ):
                raise ValueError("bad index %r for %r in %r" % (pos, code, dim_id))
            order[pos] = str(code)
    else:
        raise ValueError("dimension %r category index missing" % dim_id)
    if len(order) != size or None in order:
        raise ValueError("dimension %r has %d categories, size says %d" % (dim_id, len(order), size))
    return order


def observations(data, max_cells=10000):
    if not isinstance(data, dict):
        raise ValueError("dataset must be a dict")
    ids, sizes, dims = data.get("id"), data.get("size"), data.get("dimension")
    if (
        not (isinstance(ids, list) and isinstance(sizes, list) and isinstance(dims, dict))
        or len(ids) != len(sizes)
        or not ids
    ):
        raise ValueError("id, size and dimension are missing or inconsistent")
    if any(not isinstance(s, int) or isinstance(s, bool) or s < 0 for s in sizes):
        raise ValueError("size entries must be non-negative integers")
    if not all(isinstance(k, str) for k in ids) or len(set(ids)) != len(ids) or "value" not in data:
        raise ValueError("invalid axes or missing values")
    if 0 in sizes:
        return []
    total = 1
    for s in sizes:
        total *= s
    if total > max_cells:
        raise ValueError("%d cells exceeds limit of %d" % (total, max_cells))
    codes = [_categories(d, s, dims) for d, s in zip(ids, sizes)]
    get_value = _lookup(data.get("value"), total, "value")
    get_status = _lookup(data.get("status"), total, "status")
    out = []
    for i, combo in enumerate(product(*codes)):  # row-major, last dim fastest
        v, st = get_value(i), get_status(i)
        if v is not None and (isinstance(v, bool) or not isinstance(v, Real)):
            raise ValueError("value at %d is not numeric: %r" % (i, v))
        if st is not None and not isinstance(st, str):
            raise ValueError("status at %d is not a string: %r" % (i, st))
        out.append({"dimensions": dict(zip(ids, combo)), "value": v, "status": st or None})
    return out
