# frozen_string_literal: true

require "minitest/autorun"
require "json"
require "digest"
require_relative "../scripts/validate_manifest"

class FsaAiManifestTest < Minitest::Test
  FIXTURE = File.expand_path("fixtures/upstream.valid.yml", __dir__)

  def test_valid_fixture_is_accepted
    assert_empty FsaAiManifest.errors(FsaAiManifest.load(FIXTURE))
  end

  def test_current_manifest_is_accepted
    path = File.expand_path("../config/upstream.yml", __dir__)
    assert_empty FsaAiManifest.errors(FsaAiManifest.load(path))
  end

  def test_moving_branch_tracking_is_rejected
    manifest = FsaAiManifest.load(FIXTURE)
    manifest["upstream"]["moving_branch_tracking"] = true
    assert FsaAiManifest.errors(manifest).any? { |issue| issue.include?("moving_branch_tracking") }
  end

  def test_bdfs_cannot_be_replaced
    manifest = FsaAiManifest.load(FIXTURE)
    manifest["foundation"]["namespace"]["replaceable"] = true
    assert FsaAiManifest.errors(manifest).any? { |issue| issue.include?("replaceable") }
  end

  def test_live_provider_calls_are_rejected
    manifest = FsaAiManifest.load(FIXTURE)
    manifest["safety"]["live_provider_calls"] = true
    assert FsaAiManifest.errors(manifest).any? { |issue| issue.include?("live_provider_calls") }
  end

  def test_mutating_workflow_dispatch_is_rejected
    manifest = FsaAiManifest.load(FIXTURE)
    manifest["safety"]["workflow_dispatch"] = true
    assert FsaAiManifest.errors(manifest).any? { |issue| issue.include?("workflow_dispatch") }
  end

  def test_unpinned_moving_revision_is_rejected
    manifest = FsaAiManifest.load(FIXTURE)
    manifest["upstream"]["revision"] = "main"
    assert FsaAiManifest.errors(manifest).any? { |issue| issue.include?("upstream.revision") }
  end

  def test_non_mapping_document_is_rejected
    assert_includes FsaAiManifest.errors(["not", "a", "mapping"]).first, "YAML mapping"
  end
end


class FsaAiArtexContractTest < Minitest::Test
  ROOT = File.expand_path("..", __dir__)
  FIXTURES = File.join(ROOT, "tests", "fixtures")
  SCHEMAS = File.join(ROOT, "schema")

  def read_json(path)
    JSON.parse(File.read(path, encoding: "UTF-8"))
  end

  def test_descriptor_fixture_preserves_offline_only_posture
    descriptor = read_json(File.join(FIXTURES, "artex-capability.valid.json"))
    assert_equal "1.0", descriptor.fetch("contract_version")
    assert_equal "BDFS-Blended-Namespace", descriptor.dig("namespace", "authority")
    assert_equal true, descriptor.dig("execution_posture", "descriptor_only")
    %w[active_assessment worker_execution network_access tool_execution].each do |key|
      assert_equal false, descriptor.dig("execution_posture", key), key
    end
    assert_match(/\A[0-9a-f]{40}\z/, descriptor.dig("source", "revision"))
  end

  def test_evidence_fixture_is_quarantined_and_not_verified
    evidence = read_json(File.join(FIXTURES, "artex-evidence.valid.json"))
    assert_equal "untrusted-quarantined", evidence.dig("trust", "state")
    assert_equal "not-verified", evidence.dig("trust", "verification_state")
    assert_equal false, evidence.dig("trust", "reported_verified")
    assert evidence.dig("evidence", "bdfs_uri").start_with?("bdfs://"), evidence.dig("evidence", "bdfs_uri"))
  end

  def test_evidence_digest_matches_fixture_bytes
    evidence = read_json(File.join(FIXTURES, "artex-evidence.valid.json"))
    bytes = File.binread(File.join(FIXTURES, "artex-evidence-01.txt"))
    assert_equal evidence.dig("evidence", "sha256"), Digest::SHA256.hexdigest(bytes)
  end

  def test_schemas_are_versioned_and_restrictive
    %w[artex-capability-descriptor-v1.schema.json artex-evidence-import-v1.schema.json].each do |name|
      schema = read_json(File.join(SCHEMAS, name))
      assert_equal "https://json-schema.org/draft/2020-12/schema", schema.fetch("$schema")
      assert_equal false, schema.fetch("additionalProperties")
      assert_includes schema.fetch("required"), "contract_version"
    end
  end

  def test_reported_verified_cannot_change_import_trust_state
    evidence = read_json(File.join(FIXTURES, "artex-evidence.valid.json"))
    evidence["trust"]["reported_verified"] = true
    assert_equal "untrusted-quarantined", evidence.dig("trust", "state")
    assert_equal "not-verified", evidence.dig("trust", "verification_state")
  end
end
