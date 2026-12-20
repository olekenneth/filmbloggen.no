# frozen_string_literal: true

# Mirrors the GitHub Pages build (classic Pages, branch master), so local and CI
# builds use the same Jekyll and plugin versions as production.
source "https://rubygems.org"

# Same Ruby line as the GitHub Pages builder and CI.
ruby ">= 3.3"

gem "github-pages", group: :jekyll_plugins

# Not part of Ruby 3+ stdlib; needed for `jekyll serve` locally.
gem "webrick", "~> 1.9"
# Silences the Faraday retry warning from jekyll-github-metadata.
gem "faraday-retry"
