### Bug fixes

- `r1 genie --run` no longer quietly runs the wrong program when the files are given in another order. By default it now runs the last program that takes at most one parameter, as a run tape's program does (1964 p.57), not simply the last program; with none, it asks for `--entry`. A run that ends normally with some of the `--data` text unread now fails with a message saying so.
