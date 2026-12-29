"""The package PyPI installs: its copy of the server, its version, what it needs and its registry entry. Offline."""

import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
PYPROJECT = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
SERVER = (ROOT / "server.py").read_text(encoding="utf-8")


class PackageTest(unittest.TestCase):
    def test_the_two_copies_of_the_server_are_the_same(self):
        # server.py at the root is what a setup from source runs; the package is what PyPI installs
        self.assertEqual(SERVER, (ROOT / "src" / "eric_education_mcp_server" / "server.py").read_text(encoding="utf-8"))

    def test_the_package_has_the_version_the_server_reports(self):
        # pyproject.toml is what PyPI reads; SERVER_VERSION is what a client is told
        package = re.search(r'(?m)^version = "([^"]+)"$', PYPROJECT).group(1)
        reported = re.search(r'(?m)^SERVER_VERSION = "([^"]+)"$', SERVER).group(1)
        self.assertEqual(package, reported)

    def test_the_package_needs_what_requirements_txt_lists(self):
        listed = [
            line.strip()
            for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")
        ]
        needed = re.findall(r'"([^"]+)"', re.search(r"(?ms)^dependencies = \[$(.*?)^\]$", PYPROJECT).group(1))
        self.assertTrue(listed)
        self.assertEqual(sorted(needed), sorted(listed))

    def test_the_registry_entry_is_for_this_package_and_version(self):
        # server.json is what the MCP Registry lists
        entry = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
        name = re.search(r'(?m)^name = "([^"]+)"$', PYPROJECT).group(1)
        version = re.search(r'(?m)^version = "([^"]+)"$', PYPROJECT).group(1)
        package = entry["packages"][0]
        self.assertEqual((package["registryType"], package["identifier"]), ("pypi", name))
        self.assertEqual((entry["version"], package["version"]), (version, version))
        # The registry looks for this line on the package's PyPI page, which is the README
        self.assertIn(f'<!-- mcp-name: {entry["name"]} -->', (ROOT / "README.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
