#!/usr/bin/env ruby
# frozen_string_literal: true

require "yaml"

module FsaAiManifest
  REQUIRED = {
    "schema_version" => 1,
    "component.id" => "fsa-ai",
    "component.role" => "downstream-integration",
    "component.repository" => "Interested-Deving-1896/fork-sync-all",
    "component.path" => "fsa-ai/",
    "upstream.repository" => "Interested-Deving-1896/Agnostic-Unified-AI-Agent-Framework",
    "upstream.relationship" => "downstream-derivative",
    "upstream.revision_policy" => "immutable-commit-sha-required",
    "upstream.moving_branch_tracking" => false,
    "foundation.namespace.provider" => "BDFS",
    "foundation.namespace.capability" => "blended-namespace",
    "foundation.namespace.required" => true,
    "foundation.namespace.replaceable" => false,
    "foundation.namespace.fallback" => "authenticated-namespace-gateway-only",
    "integration.authorization_authority" => "FSA-1011",
    "integration.execution_mode" => "offline-and-report-only",
    "sync.automatic_pull" => false,
    "sync.automatic_push" => false,
    "sync.mirror_propagation" => false,
    "sync.reviewed_upstream_pin_updates" => true,
    "sync.downstream_conflict_policy" => "report-and-stop",
    "standalone_derivative.planned" => true,
    "standalone_derivative.repository" => "Interested-Deving-1896/FSA-AI",
    "standalone_derivative.source_of_truth" => "fsa-ai/",
    "safety.default_deny" => true,
    "safety.live_provider_calls" => false,
    "safety.credential_reads_or_changes" => false,
    "safety.shell_or_tool_execution" => false,
    "safety.workflow_dispatch" => false,
    "safety.repository_mutations" => false,
    "safety.mirror_writes" => false,
    "safety.release_or_deployment" => false,
    "safety.production_activation" => false
  }.freeze

  def self.value_at(document, dotted_path)
    dotted_path.split(".").reduce(document) do |node, key|
      return nil unless node.is_a?(Hash)
      node[key]
    end
  end

  def self.errors(document)
    return ["manifest must be a YAML mapping"] unless document.is_a?(Hash)

    issues = REQUIRED.filter_map do |path, expected|
      actual = value_at(document, path)
      "#{path}: expected #{expected.inspect}, got #{actual.inspect}" unless actual == expected
    end

    revision = value_at(document, "upstream.revision")
    unless revision.is_a?(String) && (revision == "pending-reviewed-pin" || revision.match?(/\A[0-9a-f]{40}\z/))
      issues << "upstream.revision: must be pending-reviewed-pin or a 40-character lowercase commit SHA"
    end

    %w[provider_adapters bdfs_runtime_adapter engine_registry_binding runner_binding workflow_binding conformance_suite].each do |key|
      value = value_at(document, "integration.#{key}")
      issues << "integration.#{key}: must be a non-empty status string" unless value.is_a?(String) && !value.strip.empty?
    end

    issues
  end

  def self.load(path)
    YAML.safe_load_file(path, permitted_classes: [], permitted_symbols: [], aliases: false)
  end
end

if $PROGRAM_NAME == __FILE__
  path = ARGV.fetch(0, File.expand_path("../config/upstream.yml", __dir__))
  begin
    issues = FsaAiManifest.errors(FsaAiManifest.load(path))
    if issues.empty?
      puts "FSA-AI manifest valid: #{path}"
      exit 0
    end
    warn issues.map { |issue| "- #{issue}" }.join("\n")
    exit 1
  rescue Psych::Exception, SystemCallError => error
    warn "Unable to load FSA-AI manifest: #{error.message}"
    exit 2
  end
end
