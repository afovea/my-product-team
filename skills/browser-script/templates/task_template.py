"""
Description: one line saying what this script does
Inputs: URL arguments and any others
Output: the fields in the JSON line
Irreversible: none
Sign-in: no
Overrides: none
Last verified: never
"""
import browserkit as bk

URL = "https://example.com/"


def main():
    args = bk.parser().parse_args()  # sign-in scripts: bk.parser(profile="site-account")
    with bk.session(args, URL) as page:
        # Use role, label and text locators. Wait on conditions, never sleep.
        heading = page.get_by_role("heading").first.inner_text()
        # Checks decide whether the result can be trusted. At least one is required.
        bk.check("heading is not empty", heading.strip())
        bk.emit(heading=heading)


if __name__ == "__main__":
    main()
