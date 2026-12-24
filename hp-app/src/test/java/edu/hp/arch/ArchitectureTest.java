package edu.hp.arch;

import com.tngtech.archunit.core.importer.ImportOption;
import com.tngtech.archunit.junit.AnalyzeClasses;
import com.tngtech.archunit.junit.ArchTest;
import com.tngtech.archunit.lang.ArchRule;
import com.tngtech.archunit.library.Architectures;

import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.classes;
import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.noClasses;

@AnalyzeClasses(
        packages = "edu.hp",
        importOptions = ImportOption.DoNotIncludeTests.class
)
class ArchitectureTest {

    @ArchTest
    static final ArchRule layer_dependencies_are_respected =
            Architectures.layeredArchitecture()
                    .consideringOnlyDependenciesInLayers()
                    .layer("Contracts").definedBy("edu.hp.contracts..")
                    .layer("Mech").definedBy("edu.hp.mech..")
                    .layer("Worlds").definedBy("edu.hp.worlds..", "edu.hp.gen..", "edu.hp.bench.ood..")
                    .layer("Engine").definedBy("edu.hp.cache..", "edu.hp.client..", "edu.hp.probe..",
                            "edu.hp.rollout..", "edu.hp.runtime..", "edu.hp.store..")
                    .layer("App").definedBy("edu.hp.cli..", "edu.hp.web..")
                    .whereLayer("Contracts").mayNotAccessAnyLayer()
                    .whereLayer("Mech").mayOnlyAccessLayers("Contracts")
                    .whereLayer("Worlds").mayOnlyAccessLayers("Contracts")
                    .whereLayer("Engine").mayOnlyAccessLayers("Contracts", "Mech", "Worlds")
                    .whereLayer("App").mayOnlyAccessLayers("Contracts", "Mech", "Worlds", "Engine");

    @ArchTest
    static final ArchRule mech_must_not_depend_on_spring =
            noClasses()
                    .that().resideInAPackage("edu.hp.mech..")
                    .should().dependOnClassesThat().resideInAPackage("org.springframework..");

    @ArchTest
    static final ArchRule worlds_must_not_depend_on_spring =
            noClasses()
                    .that().resideInAnyPackage("edu.hp.worlds..", "edu.hp.gen..", "edu.hp.bench.ood..")
                    .should().dependOnClassesThat().resideInAPackage("org.springframework..");

    @ArchTest
    static final ArchRule contracts_must_remain_leaf_module =
            classes()
                    .that().resideInAPackage("edu.hp.contracts..")
                    .should().onlyDependOnClassesThat()
                    .resideOutsideOfPackages(
                            "edu.hp.mech..",
                            "edu.hp.worlds..",
                            "edu.hp.gen..",
                            "edu.hp.bench.ood..",
                            "edu.hp.cache..",
                            "edu.hp.client..",
                            "edu.hp.probe..",
                            "edu.hp.rollout..",
                            "edu.hp.runtime..",
                            "edu.hp.store..",
                            "edu.hp.cli..",
                            "edu.hp.web.."
                    );
}