# clusters/

One committed `<name>.env` per cluster you run on, in the format of `cluster.env.example`:
partitions, modules, scratch path, array limits. No secrets (those live in
`~/.config/rlab/keys.env` on the cluster). `make bootstrap-remote` and `make deploy` symlink
`clusters/$HPC_CLUSTER.env` to `cluster.env` on the remote, so the cluster configuration is
versioned with the code and nothing is edited by hand over there.
