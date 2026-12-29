import pytest

from app import frontmatter
from app.digest import Digest, Idea
from app.items import Item
from app.wiki import NotWritable, Wiki, slugify


def add(wiki, title="Silk", topic="Trade", **item):
    digest = Digest(title=title, author="", summary="S.", topic=topic, incomplete=False,
                    ideas=[Idea(idea=f"Idea from {title}.", quote="", where="")])
    return wiki.add_source(Item(id="i", created="2026-01-02T00:00:00", kind="text",
                                title=title, **item), digest)


def test_own_words_on_a_topic_page_are_kept(tmp_path):
    wiki = Wiki(tmp_path)
    page, topic = add(wiki)
    path = tmp_path / "wiki" / "topics" / f"{topic}.md"
    path.write_text(path.read_text("utf-8").replace("# Trade\n", "# Trade\n\nMy own words.\n")
                    + "\n## My questions\n", "utf-8")
    add(wiki, "Paper")
    text = path.read_text("utf-8")
    assert "My own words." in text and "## My questions" in text
    assert "Idea from Silk." in text and "Idea from Paper." in text
    for name in (page, "s_2026-01-02_paper"):
        wiki.remove_source(name, topic)
    assert path.exists() and "My own words." in path.read_text("utf-8")


def test_same_title_gets_its_own_page(tmp_path):
    wiki = Wiki(tmp_path)
    assert add(wiki)[0] == "s_2026-01-02_silk"
    assert add(wiki)[0] == "s_2026-01-02_silk-2"


def test_folders_owned_by_the_user_are_never_written(tmp_path):
    wiki = Wiki(tmp_path)
    for path in ("wiki/personal/health/x.md", "wiki/Personal/Health/x.md", "wiki/../secret.md", "items/x.md"):
        with pytest.raises(NotWritable):
            wiki._write(tmp_path / path, "x")


def test_a_broken_page_does_not_stop_the_app(tmp_path):
    wiki = Wiki(tmp_path)
    add(wiki)
    (tmp_path / "wiki" / "topics" / "tp_broken.md").write_text("---\na: [\n---\n", "utf-8")
    assert [t["title"] for t in wiki.all_topics()] == ["Trade"]


def test_slugs():
    assert slugify("Größe & Maß: Teil 1") == "grosse-mass-teil-1"
    assert slugify("歴史") == "歴史"
    assert slugify("!!!") == "untitled"


def test_frontmatter_round_trip():
    data = {"title": "Ein: Titel", "topic": "[[tp_x]]"}
    assert frontmatter.parse(frontmatter.render(data, "Text")) == (data, "Text\n")


def test_the_sample_notes_open():
    from pathlib import Path
    from app.items import ItemStore
    sample = Path(__file__).parent.parent / "sample_vault"
    wiki = Wiki(sample)
    assert [(t["title"], t["count"]) for t in wiki.all_topics()] == [("Statistics", 1), ("Trade history", 1)]
    assert all(wiki.source(i.page) and wiki.topic(i.topic) for i in ItemStore(sample).all())
