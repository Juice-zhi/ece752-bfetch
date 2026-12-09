#pragma once

#include <stdexcept>
#include <string_view>

enum class CoreHistoryPolicy { ResolvedPrefix, CbpFetch };
enum class BFetchTrainingPolicy { Retirement, ResolvedPrefix };

inline CoreHistoryPolicy CORE_HISTORY_POLICY = CoreHistoryPolicy::ResolvedPrefix;
inline BFetchTrainingPolicy BFETCH_TRAINING_POLICY = BFetchTrainingPolicy::Retirement;

inline const char *policy_name(CoreHistoryPolicy p)
{
    return p == CoreHistoryPolicy::ResolvedPrefix ? "resolved-prefix" : "cbp-fetch";
}

inline const char *policy_name(BFetchTrainingPolicy p)
{
    return p == BFetchTrainingPolicy::Retirement ? "retirement" : "resolved-prefix";
}

inline CoreHistoryPolicy core_history_policy(std::string_view name)
{
    if (name == "resolved-prefix") return CoreHistoryPolicy::ResolvedPrefix;
    if (name == "cbp-fetch") return CoreHistoryPolicy::CbpFetch;
    throw std::invalid_argument("unsupported core history policy");
}

inline BFetchTrainingPolicy bfetch_training_policy(std::string_view name)
{
    if (name == "retirement") return BFetchTrainingPolicy::Retirement;
    if (name == "resolved-prefix") return BFetchTrainingPolicy::ResolvedPrefix;
    throw std::invalid_argument("unsupported B-Fetch training policy");
}

inline void validate_predictor_policies(CoreHistoryPolicy policy, bool enabled, bool core_walk, bool shadow)
{
    if (policy == CoreHistoryPolicy::CbpFetch && enabled && (core_walk || shadow))
        throw std::invalid_argument("cbp-fetch history cannot seed a core walk or shadow observer");
}
