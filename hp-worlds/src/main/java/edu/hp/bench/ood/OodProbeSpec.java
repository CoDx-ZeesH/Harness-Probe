package edu.hp.bench.ood;

import edu.hp.contracts.Ct1Enums.ConfigId;

import java.util.List;
import java.util.Map;
import java.util.Objects;

public record OodProbeSpec(
        String probeId,
        String category,
        ConfigId targetConfig,
        List<String> perturbedTools,
        Map<String, String> toolAliases
) {
    public OodProbeSpec {
        Objects.requireNonNull(probeId, "probeId must not be null");
        Objects.requireNonNull(category, "category must not be null");
        Objects.requireNonNull(targetConfig, "targetConfig must not be null");
        perturbedTools = perturbedTools == null ? List.of() : List.copyOf(perturbedTools);
        toolAliases = toolAliases == null ? Map.of() : Map.copyOf(toolAliases);
    }

    public String resolveTool(String candidateName) {
        if (candidateName == null) {
            return null;
        }
        return toolAliases.getOrDefault(candidateName, candidateName);
    }
}