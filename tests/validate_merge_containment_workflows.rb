#!/usr/bin/env ruby
# Parse the real repository workflow YAML and assert that known privileged
# default-branch entrypoints remain visible to the offline containment audit.
require "yaml"

def fail!(message)
  warn "FAIL: #{message}"
  exit 1
end

def deep_strings(value)
  case value
  when Hash
    value.flat_map { |key, child| [key.to_s] + deep_strings(child) }
  when Array
    value.flat_map { |child| deep_strings(child) }
  when String
    [value]
  else
    []
  end
end

def collect_values(value, wanted_key, found = [])
  case value
  when Hash
    value.each do |key, child|
      found << child if key.to_s == wanted_key
      collect_values(child, wanted_key, found)
    end
  when Array
    value.each { |child| collect_values(child, wanted_key, found) }
  end
  found
end

def trigger_events(document)
  trigger = document["on"] || document[true] || {}
  case trigger
  when Hash then trigger.keys.map(&:to_s)
  when String then [trigger]
  when Array then trigger.map(&:to_s)
  else []
  end
end

def has_write_permission?(document, permission)
  collect_values(document, "permissions").any? do |map|
    map.is_a?(Hash) && map[permission].to_s == "write"
  end
end

workflow_paths = Dir.glob(".github/workflows/**/*.{yml,yaml}").sort
fail!("no workflow YAML files found") if workflow_paths.empty?

documents = {}
workflow_paths.each do |path|
  begin
    parsed = YAML.safe_load_file(path, permitted_classes: [], permitted_symbols: [], aliases: true)
  rescue StandardError => error
    fail!("could not parse #{path}: #{error.class}: #{error.message}")
  end
  fail!("#{path} is not a workflow mapping") unless parsed.is_a?(Hash)
  jobs = parsed["jobs"]
  fail!("#{path} has no jobs mapping") unless jobs.is_a?(Hash)
  documents[path] = parsed
end

def assert_workflow!(documents, path, events:, strings: [], write_permissions: [])
  document = documents[path]
  fail!("missing required workflow #{path}") unless document
  actual_events = trigger_events(document)
  missing_events = events - actual_events
  fail!("#{path} is missing triggers: #{missing_events.join(", ")}") unless missing_events.empty?
  flattened = deep_strings(document)
  missing_strings = strings.reject { |needle| flattened.any? { |item| item.include?(needle) } }
  fail!("#{path} is missing structural evidence: #{missing_strings.join(", ")}") unless missing_strings.empty?
  missing_permissions = write_permissions.reject { |permission| has_write_permission?(document, permission) }
  fail!("#{path} is missing expected write-permission evidence: #{missing_permissions.join(", ")}") unless missing_permissions.empty?
end

assert_workflow!(
  documents, ".github/workflows/pr-automation.yml",
  events: ["pull_request", "pull_request_review"],
  strings: ["bash scripts/pr-automation.sh", "SYNC_TOKEN"],
  write_permissions: ["pull-requests", "issues"]
)
pr_automation_steps = documents.fetch(".github/workflows/pr-automation.yml").fetch("jobs").values.flat_map { |job| job.fetch("steps", []) }
pr_checkout = pr_automation_steps.find { |step| step["uses"].to_s.start_with?("actions/checkout@") }
fail!("pr-automation.yml has no checkout step") unless pr_checkout
checkout_ref = (pr_checkout["with"] || {})["ref"]
fail!("pr-automation.yml unexpectedly pins a non-PR checkout ref; review this assertion") unless checkout_ref.nil?
puts "Detected pull_request default merge-ref checkout before PR automation script execution."

assert_workflow!(
  documents, ".github/workflows/vouch-check-pr.yml",
  events: ["pull_request_target"],
  strings: ["scripts/vouch-check-pr.sh", "SYNC_TOKEN"]
)
assert_workflow!(
  documents, ".github/workflows/labeler.yml",
  events: ["pull_request_target"],
  write_permissions: ["pull-requests", "issues"]
)
assert_workflow!(
  documents, ".github/workflows/auto-merge-prs.yml",
  events: ["workflow_run", "workflow_dispatch", "schedule"],
  strings: ["scripts/auto-merge-prs.sh", "SYNC_TOKEN"],
  write_permissions: ["contents", "pull-requests"]
)
assert_workflow!(
  documents, ".github/workflows/merge-ready-prs.yml",
  events: ["workflow_dispatch"],
  strings: ["scripts/merge-ready-prs.sh", "SYNC_TOKEN"],
  write_permissions: ["pull-requests"]
)
assert_workflow!(
  documents, ".github/workflows/rebase-prs.yml",
  events: ["workflow_run", "workflow_dispatch", "schedule"],
  strings: ["scripts/rebase-prs.sh", "SYNC_TOKEN"],
  write_permissions: ["contents", "pull-requests"]
)

puts "Parsed #{workflow_paths.length} workflow YAML files."
puts "Confirmed six known privileged PR/merge/rebase entrypoints remain detectable."
puts "This is structural inventory evidence, not a complete transitive writer call graph."
