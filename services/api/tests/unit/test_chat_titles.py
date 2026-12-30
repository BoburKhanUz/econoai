import pytest

from app.chat.service import make_title, plain_title


@pytest.mark.parametrize(
    ("text", "title"),
    [
        ("### **Masala: Talab va taklif**\n\nQd = 100 - 4P", "Masala: Talab va taklif Qd = 100 - 4P"),
        ("# Inflyatsiya nima?", "Inflyatsiya nima?"),
        ("Birinchi qism\n## Ikkinchi qism", "Birinchi qism Ikkinchi qism"),
        ("Q = L**0.5 * K**0.5 ni tushuntir", "Q = L**0.5 * K**0.5 ni tushuntir"),
        ("C# da hisoblash", "C# da hisoblash"),
        ("**", "**"),
    ],
)
def test_title_has_no_markdown_marks(text, title):
    assert make_title(text) == title


def test_long_title_is_cut_after_the_marks_are_removed():
    title = make_title("### **" + "Masala " * 20)
    assert title.startswith("Masala") and title.endswith("…") and len(title) <= 60


def test_titles_stored_with_marks_are_shown_without_them():
    assert plain_title("### **Masala: Ishlab chiqarish funks…") == "Masala: Ishlab chiqarish funks…"
    assert plain_title(None) is None
