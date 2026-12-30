# Gitea runner

This runs the workflows of [Gitea Actions](https://docs.gitea.com/usage/actions/overview), such as tests after a push, for the [gitea](../gitea/README.md) stack on the same server.

**A workflow can control every container on the server**, because the runner has access to Docker. Only let people you trust push workflows.

## Turn it on

1. In Gitea, open **Site Administration → Actions → Runners → Create new Runner** and copy the token.
2. Put it in the server's vault as `vault_gitea_runner_token`, with `just edit vault --host pinas`.
3. [Turn the stack on](../README.md#turn-a-stack-on).

Jobs run on the Docker network `stacks`, where they find Gitea at `http://gitea:3000`. They can also reach the other apps there.

The runner's registration with Gitea is in `<fast drive>/appdata/gitea-runner`, which the backup covers.
