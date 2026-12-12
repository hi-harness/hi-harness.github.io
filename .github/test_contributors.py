import unittest

from contributors import collect


class ContributorsTest(unittest.TestCase):
    def test_merge_authors_union_without_bots_or_unmerged_pulls(self):
        def user(uid):
            return {"type": "User", "login": f"name-{uid}", "id": uid}

        def pr(uid, n):
            return {"user": user(uid), "number": n, "title": "A change", "merged_at": f"2026-12-{n:02}T00:00:00Z"}

        result = collect([user(1), user(2)], [
            pr(1, 1), pr(1, 3), pr(1, 3), pr(3, 2),
            dict(pr(4, 5), merged_at=None), dict(pr(5, 6), user={"type": "Bot"}),
        ])
        self.assertEqual(set(result), {1, 2, 3})
        self.assertEqual([p["n"] for p in result[1]["prs"]], [3, 1])
        self.assertEqual(result[2]["prs"], [])
        with self.assertRaises(ValueError):
            collect([user(1)], [])


if __name__ == "__main__":
    unittest.main()
