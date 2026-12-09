# Rebuild when the expanded compiler or linker command changes. Keeping the
# stamp mtime on identical commands allows ordinary incremental builds.
quote_command = '$(subst ','"'"',$(1))'
.compile-options: effective_command = $(COMPILE_CMD)
.link-options: effective_command = $(LINK_CMD) [libraries: $(LIBS)]
.compile-options .link-options: FORCE
	@set -e; tmp=$$(mktemp .make-options.XXXXXX); trap 'rm -f "$$tmp"' EXIT; \
	printf '%s\n' $(call quote_command,$(effective_command)) > "$$tmp"; \
	cmp -s "$$tmp" "$@" || mv -f "$$tmp" "$@"
