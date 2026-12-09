# Research provenance

- Before an architectural change, identify the reference revision, working-tree differences, simulator binary and original experiment command. Preserve existing experiment outputs.
- Record which inputs can influence each decision, when the simulated machine obtains them, and how the change affects resources, feedback and timing. Keep oracle and measurement-only information out of real predictor decisions.
- For reported results, retain a reproducible command, input identities, configuration, toolchain, seed policy, raw log locations, metric denominators and cohort selection rule. Label synthetic tests, trace measurements and analytical estimates explicitly.
- Compare the disabled configuration with the reference and record negative results, unexecuted checks and uncertainties alongside successes. Link the evidence from the research note. Keep bulk traces and generated binaries outside Git.
