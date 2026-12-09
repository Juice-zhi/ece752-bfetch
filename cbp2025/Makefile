# /*
# 
# Copyright (c) 2019, North Carolina State University
# All rights reserved.
# 
# Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are met:
# 
# 1. Redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer.
# 
# 2. Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following disclaimer in the documentation and/or other materials provided with the distribution.
# 
# 3. The names “North Carolina State University”, “NCSU” and any trade-name, personal name,
# trademark, trade device, service mark, symbol, image, icon, or any abbreviation, contraction or
# simulation thereof owned by North Carolina State University must not be used to endorse or promote products derived from this software without prior written permission.
# 
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
# SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF
# THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
# 
# */
# 
# // Author: Eric Rotenberg (ericro@ncsu.edu)

CC = $(CXX)
OPT = -O3
LIBS = -lz $(shell pkg-config --static --libs libcrypto)
FLAGS = -std=c++17 $(OPT)
COMPILE_CMD = $(CC) $(DEBUG_FLAGS) $(CPPFLAGS) $(CXXFLAGS) $(FLAGS) -I.
LINK_CMD = $(CC) $(DEBUG_FLAGS) $(CXXFLAGS) $(OPT) $(LDFLAGS)
OBJ = cond_branch_predictor_interface.o my_cond_branch_predictor.o
RUNLTS_DIR = predictors/runlts
RUNLTS_OBJ = $(RUNLTS_DIR)/cond_branch_predictor_interface.o $(RUNLTS_DIR)/my_cond_branch_predictor.o

DEBUG=0
ifeq ($(DEBUG), 1)
    DEBUG_FLAGS = -ggdb3
endif

.PHONY: all lib clean FORCE
all: cbp
# The separate cbp_runlts target requires the team-specific source adapter.

# Let the submake check transitive dependencies. The archive's *actual*
# modification time controls relinking in both predictor builds.
lib: lib/libcbp.a
lib/libcbp.a: FORCE
	$(MAKE) -C lib libcbp.a

cbp: $(OBJ) lib/libcbp.a .link-options
	$(LINK_CMD) -o $@ $(filter-out .link-options,$^) $(LIBS)

cbp_runlts: $(RUNLTS_OBJ) lib/libcbp.a .link-options
	$(LINK_CMD) -o $@ $(filter-out .link-options,$^) $(LIBS)

%.o: %.cc Makefile .compile-options
	$(COMPILE_CMD) -MMD -MP -c -o $@ $<

# Bootstrap dependency metadata if migrating a tree with prebuilt objects.
$(foreach o,$(OBJ) $(RUNLTS_OBJ),$(if $(wildcard $(o:.o=.d)),,$(eval $(o): FORCE)))
-include $(OBJ:.o=.d) $(RUNLTS_OBJ:.o=.d)

include build-options.mk

clean:
	rm -f .compile-options .link-options *.o *.d cbp cbp_runlts $(RUNLTS_DIR)/*.o $(RUNLTS_DIR)/*.d
	$(MAKE) -C lib clean
