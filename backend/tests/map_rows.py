"""The answer of /api/map as a list of dicts, unpacked the way frontend/src/dataset.js does."""


def unpack(data):
    columns = {}
    for name, sent in data["columns"].items():
        if isinstance(sent, dict):
            full, i = [None] * data["count"], 0
            for step, value in zip(sent["at"], sent["is"]):
                i += step
                full[i] = value
            sent = full
        columns[name] = sent
    rows = [dict(zip(columns, values)) for values in zip(*columns.values())]
    date = 0
    for row in rows:
        for name, table in data["shared"].items():
            if row[name] is not None:
                row[name] = [table[v] for v in row[name]] if name == "skills" else table[row[name]]
        place = row.pop("place")
        row |= {name: values[place] for name, values in data["places"].items()}
        if row["date"] is not None:
            row["date"] = date = date - row["date"]
    return rows
