# Gitea runner

Runs the workflows of Gitea Actions, such as tests after a push, for the [gitea](../gitea/README.md) stack on the same server ([about Gitea Actions](https://docs.gitea.com/usage/actions/overview)).

A workflow can control every container on the server, because the runner has access to Docker. Only let people you trust push workflows.

## Turn it on

1. In Gitea, open **Site Administration → Actions → Runners → Create new Runner** and copy the token.
2. Put it in the server's vault as `vault_gitea_runner_token`, with `just edit vault --host pinas`.
3. [Turn the stack on](../README.md#turn-a-stack-on), with `gitea-runner` after `gitea` in `stacks`.

The runner reaches Gitea inside Docker, at `http://gitea:3000`, so it works without a web name. Its jobs run on the same Docker network, `stacks`, to check out code from that address. They can also reach the other apps there.

## Data

`<fast drive>/appdata/gitea-runner` has the runner's registration with Gitea. The backup covers it.
