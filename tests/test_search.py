from __future__ import annotations

from helpers import TempDbTest, make_tree
from models import SearchQuery
from utils import normalize_path_key


class SearchTests(TempDbTest):
    def setUp(self) -> None:
        super().setUp()
        make_tree(
            self.tree,
            {
                "Reports": {
                    "audit.pdf": "a",
                    "notes.txt": "unique-kosh-payload tungsten",
                },
                "Tools": {"app.exe": "x"},
            },
        )
        cat = self.db.get_category_by_name("Reports")
        self.register(
            self.tree,
            "folder",
            category_id=cat.id if cat else None,
            favorite=True,
            tags_text="office",
            description="root folder",
        )
        pdf = self.db.get_entry_by_key(normalize_path_key(self.tree / "Reports" / "audit.pdf"))
        self.db.update_entry_user_data(pdf.id, cat.id if cat else None, "annual audit", False)
        self.db.apply_tags_text(pdf.id, "finance")

    def test_partial_name_and_path(self) -> None:
        page = self.db.search(SearchQuery(text="audit"))
        self.assertTrue(any(r.name == "audit.pdf" for r in page.rows))
        page = self.db.search(SearchQuery(text="Reports"))
        self.assertGreaterEqual(page.total, 1)

    def test_kind_and_extension(self) -> None:
        files = self.db.search(SearchQuery(kind="file"))
        folders = self.db.search(SearchQuery(kind="folder"))
        self.assertTrue(all(r.kind == "file" for r in files.rows))
        self.assertTrue(all(r.kind == "folder" for r in folders.rows))
        pdfs = self.db.search(SearchQuery(extension="pdf"))
        self.assertTrue(all(r.extension == ".pdf" for r in pdfs.rows))

    def test_tag_category_description_favorite(self) -> None:
        tagged = self.db.search(SearchQuery(tag="finance"))
        self.assertEqual(tagged.total, 1)
        self.assertEqual(tagged.rows[0].name, "audit.pdf")
        desc = self.db.search(SearchQuery(description="annual"))
        self.assertEqual(desc.total, 1)
        fav = self.db.search(SearchQuery(favorites_only=True))
        self.assertGreaterEqual(fav.total, 1)

    def test_pagination_and_sort(self) -> None:
        page1 = self.db.search(SearchQuery(sort="name", limit=2, offset=0))
        page2 = self.db.search(SearchQuery(sort="name", limit=2, offset=2))
        self.assertEqual(page1.total, page2.total)
        ids1 = [r.id for r in page1.rows]
        ids2 = [r.id for r in page2.rows]
        self.assertTrue(set(ids1).isdisjoint(ids2))
        by_size = self.db.search(SearchQuery(kind="file", sort="size", descending=True))
        sizes = [r.size_bytes or 0 for r in by_size.rows]
        self.assertEqual(sizes, sorted(sizes, reverse=True))

    def test_search_mode_contents_vs_names(self) -> None:
        by_body = self.db.search(SearchQuery(text="tungsten", mode="contents"))
        self.assertTrue(any(r.name == "notes.txt" for r in by_body.rows))
        by_name = self.db.search(SearchQuery(text="tungsten", mode="names"))
        self.assertFalse(any(r.name == "notes.txt" for r in by_name.rows))
        named = self.db.search(SearchQuery(text="notes", mode="names"))
        self.assertTrue(any(r.name == "notes.txt" for r in named.rows))

    def test_search_mode_names_and_tags(self) -> None:
        tagged = self.db.search(SearchQuery(text="finance", mode="names_tags"))
        self.assertTrue(any(r.name == "audit.pdf" for r in tagged.rows))
        names_only = self.db.search(SearchQuery(text="finance", mode="names"))
        self.assertFalse(any(r.name == "audit.pdf" for r in names_only.rows))
        both = self.db.search(SearchQuery(text="tungsten", mode="all"))
        self.assertTrue(any(r.name == "notes.txt" for r in both.rows))
