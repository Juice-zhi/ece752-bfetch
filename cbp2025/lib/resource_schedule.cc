/*

Copyright (c) 2019, North Carolina State University
All rights reserved.

Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following disclaimer in the documentation and/or other materials provided with the distribution.

3. The names “North Carolina State University”, “NCSU” and any trade-name, personal name,
trademark, trade device, service mark, symbol, image, icon, or any abbreviation, contraction or
simulation thereof owned by North Carolina State University must not be used to endorse or promote products derived from this software without prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF
THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

*/

// Author: Eric Rotenberg (ericro@ncsu.edu)


#include "resource_schedule.h"

#include <stdexcept>

resource_schedule::resource_schedule(uint64_t width) : width(width) {
   if (width == 0)
      throw std::invalid_argument("resource_schedule requires a positive lane count");
}

uint64_t resource_schedule::available_cycle(uint64_t start_cycle, uint64_t max_delta) const {
   if (start_cycle < base_cycle)
      throw std::logic_error("lane request precedes the scheduler base cycle");

   auto entry = reservations.lower_bound(start_cycle);
   uint64_t cycle = start_cycle;
   // At the first gap all lanes are free. MAX_CYCLE is reserved for failure.
   while (entry != reservations.end() && entry->first == cycle && entry->second == width) {
      if (cycle - start_cycle == max_delta)
         return MAX_CYCLE;
      ++entry;
      ++cycle;
   }
   return cycle;
}

uint64_t resource_schedule::schedule(uint64_t start_cycle, uint64_t max_delta) {
   const auto cycle = available_cycle(start_cycle, max_delta);
   if (cycle != MAX_CYCLE)
      ++reservations[cycle];
   return cycle;
}

uint64_t resource_schedule::try_schedule(uint64_t try_cycle) const {
   return available_cycle(try_cycle, MAX_CYCLE);
}

void resource_schedule::advance_base_cycle(uint64_t new_base_cycle) {
   if (new_base_cycle < base_cycle)
      throw std::logic_error("lane scheduler base cycle moved backwards");
   reservations.erase(reservations.begin(), reservations.lower_bound(new_base_cycle));
   base_cycle = new_base_cycle;
}
