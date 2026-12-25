# Want to help?

**Found a bug or have an idea?** [Open an issue](https://github.com/hovercat/reply-alt/issues/new/choose). For a security hole, see [SECURITY.md](SECURITY.md) instead.

**Want to change something yourself?** For anything bigger, open an issue first, so you don't work for nothing. Then send a pull request:

- One change per pull request. Say why you want it, the code shows the rest.
- `eyes.py` comes from [eyes-alt](https://github.com/hovercat/eyes-alt). Please change it there.
- `copilot/copilot_keys.py` is the same file in alt-c, alt-fork and reply-alt. If you change it, say so in the pull request, so the others get it too.
- GitHub runs all tests. They have to be green before it can be merged.
- Your change gets the same [license](LICENSE) as the rest.

## Run the tests

You need [Claude Code](https://code.claude.com/docs). In this folder, run:

```sh
claude plugin validate .
claude plugin test .
```

To try your change in a real chat, start `claude --plugin-dir .` here.
