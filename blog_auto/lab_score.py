"""실험실 객관 점수(개선 실험 비교용). free_chain(gemini-3.5-flash-lite) 초안 + 중복 계산 1줄 수정."""
from __future__ import annotations
import re
from . import sectioned

def action_count(text: str) -> int:
    matches = set()

    for m in re.finditer(r'`([^`]+)`', text):
        matches.add(m.group(0))

    for line in text.splitlines():
        if line.lstrip().startswith('$ '):
            matches.add(line.strip())

    path_pattern = r'(?:/[a-zA-Z0-9_.-]+)+|C:\\[a-zA-Z0-9_\-\.\\]+'
    for m in re.finditer(path_pattern, text):
        matches.add(m.group(0))

    for m in re.finditer(r'--[a-zA-Z0-9\-]+', text):
        matches.add(m.group(0))

    cmd_starters = ('sudo', 'apt', 'systemctl', 'rsync', 'crontab', 'docker', 'pip', 'git', 'chmod', 'ssh')
    words = re.findall(r'\b[a-zA-Z0-9_-]+\b', text)
    for i, word in enumerate(words):
        if word in cmd_starters:
            if i + 1 < len(words):
                matches.add(f"{word} {words[i+1]}")

    return len(matches)

def num_grounded_ratio(text: str, facts_text: str) -> float:
    def extract_numbers(s: str) -> list[str]:
        raw_nums = re.findall(r'\d[\d,.]*', s)
        cleaned = []
        for n in raw_nums:
            c = n.strip('.,')
            if c:
                cleaned.append(c)
        return cleaned

    text_nums = extract_numbers(text)
    if not text_nums:
        return 1.0

    facts_nums = set(extract_numbers(facts_text))

    grounded = 0
    for n in text_nums:
        if n in facts_nums:
            grounded += 1

    ratio = grounded / len(text_nums)
    return round(ratio, 2)

def dup_count(text: str) -> int:
    parts = text.split('## ')
    sections = []
    
    for part in parts[1:]:
        lines = part.splitlines()
        title = lines[0].strip() if lines else ""
        content = "\n".join(lines[1:])
        
        paragraphs = [p.strip() for p in content.split('\n\n') if p.strip()]
        sections.append((title, paragraphs))
        
    result_dict = sectioned.dup_sentences(sections)
    
    total_dup_sentences = 0
    for sentences in result_dict.values():
        total_dup_sentences += len(sentences)
        
    return total_dup_sentences

def hook_ok(text: str) -> int:
    """첫 `## ` 칸의 첫 문장이 숫자나 질문을 담으면 1(궁금해서 읽게 만드는 서론의 대용 지표)."""
    parts = text.split("## ")
    body = "\n".join(parts[1].splitlines()[1:]).strip() if len(parts) > 1 else text.strip()
    first = re.split(r"(?<=[.!?])\s+", body, maxsplit=1)[0] if body else ""
    return int(bool(re.search(r"\d|\?", first)))


def score(text: str, facts_text: str) -> dict:
    return {
        "hook": hook_ok(text),
        "chars": len(text),
        "dup": dup_count(text),
        "actions": action_count(text),
        "grounded": num_grounded_ratio(text, facts_text)
    }
