# frozen_string_literal: true

require "minitest/autorun"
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
