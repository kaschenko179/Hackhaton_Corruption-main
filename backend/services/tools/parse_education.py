import re
from typing import Any, Dict, List
from backend.model import Education

# Дістає з form-data поля education[0][series], education[0][number], + і перетворює їх у список моделей Education.
def parse_education(form) -> List[Education]:
    
    raw_items: Dict[int, Dict[str, Any]] = {}

    for key, value in form.items():
        match = re.match(r"education\[(\d+)\]\[(\w+)\]", key)
        if not match:
            continue

        idx = int(match.group(1))
        field = match.group(2)

        if idx not in raw_items:
            raw_items[idx] = {}

        raw_items[idx][field] = value

    # Перетворюємо dict → список моделей
    return [Education(**raw_items[idx]) for idx in sorted(raw_items.keys())]
