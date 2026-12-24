# Gitea runner

Runs the Actions workflows of the [gitea](../gitea/README.md) stack on the same host ([Gitea Actions](https://docs.gitea.com/usage/actions/overview)).

## Turn it on

1. In Gitea, copy a token from **Site Administration → Actions → Runners → Create new Runner**.
2. Put it in the host's vault (`just edit vault --host pinas`) as `vault_gitea_runner_token`.
3. [Turn the stack on](../README.md#turn-a-stack-on), with `gitea-runner` after `gitea` in `stacks`.

The runner holds the Docker socket, so a workflow can control every container on the host: let only people you trust push workflows.

## Data

`<fast drive>/appdata/gitea/runner`: the runner's registration. The backup covers it.
