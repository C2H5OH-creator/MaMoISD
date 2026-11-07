"""План переноса старых характеристик. Ничего не записывает в БД."""

from collections import defaultdict
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

VALUE_FIELDS = ("val_real", "val_int", "val_str", "val_datetime", "enum_value_id")


def _numeric(raw: str, integer: bool) -> Decimal | int:
    try:
        value = Decimal(raw)
    except InvalidOperation as error:
        raise ValueError("Значение не является числом") from error
    if not value.is_finite():
        raise ValueError("NaN и бесконечность недопустимы")
    if integer:
        if value != value.to_integral_value() or not -2147483648 <= value <= 2147483647:
            raise ValueError("Значение не помещается в integer без потери точности")
        return int(value)
    if value.copy_abs() >= Decimal("1000000000000"):
        raise ValueError("Значение не помещается в numeric(18,6)")
    # Проверяем десятичную запись без арифметики и округления контекстом Decimal.
    digits = value.as_tuple().digits
    fractional = -value.as_tuple().exponent
    trailing_zeros = 0
    for digit in reversed(digits):
        if digit != 0:
            break
        trailing_zeros += 1
    if value and fractional - trailing_zeros > 6:
        raise ValueError("Для переноса потребуется округление до 6 знаков")
    return value


def _reachable_values(enum_id: int, values: list[dict]) -> set[int]:
    members = defaultdict(list)
    for value in values:
        members[value["enum_id"]].append(value)
    visited, leaves, pending = set(), set(), [enum_id]
    while pending:
        current = pending.pop()
        if current in visited:
            continue
        visited.add(current)
        for value in members[current]:
            if value["item_type"] == "value":
                leaves.add(value["id"])
            else:
                pending.append(value["child_enum_id"])
    return leaves


def _convert(spec: dict, target: dict, enum_values: list[dict]) -> dict:
    kind, raw = target["parameter_type"], spec["value"]
    if kind == "enum":
        allowed = _reachable_values(target["enum_id"], enum_values)
        value_id = spec["enum_value_id"]
        if value_id is None:
            matches = [v["id"] for v in enum_values if v["id"] in allowed and v["value"] == raw]
            if len(matches) != 1:
                raise ValueError("Текст не соответствует единственному допустимому значению перечисления")
            value_id = matches[0]
        if value_id not in allowed:
            raise ValueError("Значение не входит в перечисление параметра, включая вложенные")
        return {"enum_value_id": value_id}
    if spec["enum_value_id"] is not None:
        raise ValueError("Значение перечисления нельзя автоматически превратить в другой тип")
    if kind in {"integer", "real"}:
        return {"val_int" if kind == "integer" else "val_real": _numeric(raw, kind == "integer")}
    if kind == "string":
        return {"val_str": raw}
    if kind == "datetime":
        if any(any(digit != "0" for digit in fraction[6:]) for fraction in re.findall(r"[.,](\d+)", raw)):
            raise ValueError("Для переноса даты потребуется потеря точности после микросекунд")
        try:
            value = datetime.fromisoformat(raw)
        except ValueError as error:
            raise ValueError("Дата не соответствует формату ISO 8601") from error
        if value.tzinfo is not None:
            raise ValueError("Нельзя отбросить часовой пояс при переносе в timestamp без часового пояса")
        return {"val_datetime": value}
    raise ValueError("Неизвестный тип параметра")


def plan_specification_transfer(
    snapshot: dict[str, list[dict]], *, revision: str = "0003"
) -> dict[str, Any]:
    """Консервативный план: неоднозначность блокирует перенос, значения не угадываются.

    Поля normalized_* приходят из PostgreSQL lower/btrim, а не Python casefold:
    правила сопоставления должны совпадать с индексами установленной БД.
    """
    specs = snapshot["specifications"]
    parameters = snapshot["parameters"]
    units = snapshot["measurement_units"]
    enum_values = snapshot["enumeration_values"]
    enum_by_id = {row["id"]: row for row in enum_values}
    products = {row["id"]: row for row in snapshot["products"]}
    links, grouped = defaultdict(list), defaultdict(list)
    for link in snapshot["product_specifications"]:
        links[link["specification_id"]].append(link["product_id"])
    for spec in specs:
        grouped[spec["normalized_name"]].append(spec)
    assignments = {(row["category_id"], row["parameter_id"]): row for row in snapshot["category_parameters"]}
    current = {(row["product_id"], row["parameter_id"]): row for row in snapshot["product_parameter_values"]}
    issues, groups, proposed = [], [], {}

    def issue(code, message, **ids):
        issues.append({"code": code, "message": message, **ids})

    def unit_key(spec):
        if spec["unit_id"] is not None:
            return ("existing", spec["unit_id"])
        if spec["custom_unit_full_name"] is None:
            return None
        if not spec["normalized_unit_full_name"] or not spec["normalized_unit_short_name"]:
            raise ValueError("Название частной единицы пустое после удаления пробелов")
        candidates = [u for u in units if u["normalized_full_name"] == spec["normalized_unit_full_name"] or u["normalized_short_name"] == spec["normalized_unit_short_name"]]
        exact = [u for u in candidates if u["normalized_full_name"] == spec["normalized_unit_full_name"] and u["normalized_short_name"] == spec["normalized_unit_short_name"]]
        if len(exact) == 1 and len(candidates) == 1:
            return ("existing", exact[0]["id"])
        if candidates:
            raise ValueError("Полное и краткое названия частной единицы конфликтуют со справочником")
        return ("new", spec["normalized_unit_full_name"], spec["normalized_unit_short_name"])

    # Частные единицы должны быть совместимы и между собой, не только со справочником.
    custom_units = defaultdict(set)
    for spec in specs:
        if spec["custom_unit_full_name"] is not None:
            pair = (spec["normalized_unit_full_name"], spec["normalized_unit_short_name"])
            custom_units[("full", pair[0])].add(pair)
            custom_units[("short", pair[1])].add(pair)
    for key, pairs in sorted(custom_units.items()):
        if len(pairs) > 1:
            issue("custom_unit_conflict", "Частные единицы имеют несовместимые названия", specification_ids=[s["id"] for s in specs if (s["normalized_unit_full_name"], s["normalized_unit_short_name"]) in pairs])

    for normalized_name, rows in sorted(grouped.items()):
        ids = [row["id"] for row in rows]
        group = {"name": rows[0]["name"], "specification_ids": ids, "target": None, "values": [], "assignments_to_create": []}
        groups.append(group)
        for row in rows:
            if not links[row["id"]]:
                issue("orphan_specification", "Характеристика не связана с товарами; необходимо явно решить её судьбу", specification_ids=[row["id"]])
        candidates = [p for p in parameters if normalized_name in {p["normalized_name"], p["normalized_code"]}]
        if len(candidates) > 1:
            issue("ambiguous_parameter", "Имя или код соответствует нескольким параметрам", specification_ids=ids, parameter_ids=[p["id"] for p in candidates])
            continue
        try:
            keys = {unit_key(row) for row in rows}
        except ValueError as error:
            issue("unit_conflict", str(error), specification_ids=ids)
            continue
        if len(keys) > 1:
            issue("different_units", "Характеристики с одинаковым именем имеют разные единицы; автоматическое объединение запрещено", specification_ids=ids)
            continue
        key = keys.pop()
        if candidates:
            target = candidates[0]
            expected = ("existing", target["unit_id"]) if target["unit_id"] is not None else None
            if key != expected:
                issue("parameter_unit_conflict", "Единица характеристики отличается от единицы параметра; автоматического пересчёта нет", specification_ids=ids, parameter_ids=[target["id"]])
                continue
        else:
            enum_rows = [row for row in rows if row["enum_value_id"] is not None]
            owners = {enum_by_id[row["enum_value_id"]]["enum_id"] for row in enum_rows}
            if enum_rows and (len(enum_rows) != len(rows) or len(owners) != 1):
                issue("ambiguous_type", "Смешаны текст и перечисления либо разные перечисления; нужен явный целевой параметр", specification_ids=ids)
                continue
            target = {"id": None, "code": f"legacy_spec_{min(ids)}", "name": rows[0]["name"], "parameter_type": "enum" if enum_rows else "real" if key else "string", "enum_id": next(iter(owners)) if owners else None, "unit_id": key[1] if key and key[0] == "existing" else None}
            if any(p["normalized_code"] == target["code"] for p in parameters):
                issue("generated_code_conflict", "Предлагаемый код нового параметра уже занят", specification_ids=ids)
                continue
        group["target"] = {k: target[k] for k in ("id", "code", "name", "parameter_type", "enum_id", "unit_id")}
        group["target"]["unit_to_create"] = {"full_name": key[1], "short_name": key[2]} if key and key[0] == "new" else None
        needed = set()
        for row in rows:
            try:
                converted = _convert(row, target, enum_values)
            except ValueError as error:
                issue("invalid_value", str(error), specification_ids=[row["id"]], parameter_ids=[target["id"]] if target["id"] else [])
                continue
            group["values"].append({"specification_id": row["id"], "product_ids": sorted(links[row["id"]]), **converted})
            for product_id in links[row["id"]]:
                category_id = products[product_id]["category_id"]
                assignment = assignments.get((category_id, target["id"]))
                if assignment is None:
                    needed.add(category_id)
                numeric = converted.get("val_int", converted.get("val_real"))
                if numeric is not None and assignment and ((assignment["min_value"] is not None and numeric < assignment["min_value"]) or (assignment["max_value"] is not None and numeric > assignment["max_value"])):
                    issue("outside_bounds", "Значение нарушает диапазон назначения параметра", specification_ids=[row["id"]], product_id=product_id, parameter_ids=[target["id"]])
                target_key = target["id"] if target["id"] is not None else target["code"]
                pair = (product_id, target_key)
                existing = current.get(pair)
                old = {k: existing[k] for k in VALUE_FIELDS if existing[k] is not None} if existing else proposed.get(pair)
                if old is not None and old != converted:
                    issue("different_product_values", "У товара уже есть другое значение целевого параметра; перезапись запрещена", specification_ids=[row["id"]], product_id=product_id, parameter_ids=[target["id"]] if target["id"] else [])
                proposed[pair] = converted
        group["assignments_to_create"] = sorted(needed)

    return {
        "revision": revision, "ready": not issues,
        "summary": {"specifications": len(specs), "links": len(snapshot["product_specifications"]), "groups": len(groups), "blockers": len(issues)},
        "groups": groups, "issues": issues,
    }
