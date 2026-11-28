from congress_common.footer import footer


def test_footer_both_styles():
    how, repo = "https://data-stories.abigailhaddad.com/congress-ai/#how", "https://github.com/abigailhaddad/congress-ai-weekly"
    assert footer(how, repo) == ("Written with Claude. [How this is made](https://data-stories.abigailhaddad.com/congress-ai/#how)"
                                 " · [Code](https://github.com/abigailhaddad/congress-ai-weekly)")
    assert footer(how, repo, claude=False).startswith("[How this is made](")
