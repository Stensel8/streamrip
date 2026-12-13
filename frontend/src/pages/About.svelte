<script lang="ts">
  import { api, type About } from "../lib/api";
  import Icon from "../lib/Icon.svelte";
  import PageHead from "../lib/ui/PageHead.svelte";

  let about = $state<About | null>(null);
  let failed = $state("");
  let checking = $state(false);

  const status = $derived.by(() => {
    if (!about) return "";
    if (about.status === "current") return "You are on the newest release.";
    if (about.status === "behind") return `A newer release is out: v${about.latest}.`;
    if (about.status === "ahead") return "This is a build ahead of the newest release.";
    return "Could not check for a newer release.";
  });

  async function check(fresh = false) {
    checking = true;
    failed = "";
    try {
      about = await api<About>(`/about/api${fresh ? "?fresh=1" : ""}`);
    } catch (e) {
      failed = (e as Error).message;
    } finally {
      checking = false;
    }
  }

  check();
</script>

<PageHead title="About">
  {#snippet actions()}
    <button type="button" class="btn" disabled={checking} onclick={() => check(true)}
      >{checking ? "Checking…" : "Check again"}</button
    >
  {/snippet}
  What this build is, and where it comes from.
</PageHead>

{#if failed}
  <p class="card text-sm">{failed}</p>
{:else if !about}
  <p class="card text-sm text-muted">Reading the version…</p>
{:else}
  <section class="card">
    <dl class="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-[9rem_1fr]">
      <dt class="text-muted">Version</dt>
      <dd class="font-medium">{about.version}</dd>
      <dt class="text-muted">Newest release</dt>
      <dd>
        {#if about.latest}
          <a class="link" href={about.release} target="_blank" rel="noreferrer">v{about.latest}</a>
        {:else}
          <span class="text-muted">unknown</span>
        {/if}
      </dd>
      <dt class="text-muted">Update</dt>
      <dd>
        {status}
        {#if about.wheel}
          <a class="link ml-1" href={about.wheel} target="_blank" rel="noreferrer">Download it</a>
        {/if}
      </dd>
      <dt class="text-muted">Source</dt>
      <dd>
        <a class="link inline-flex items-center gap-1.5" href={about.repo} target="_blank" rel="noreferrer">
          {about.repo.replace(/^https?:\/\//, "")}
          <Icon name="external" class="size-3.5" />
        </a>
      </dd>
    </dl>
    {#if about.error}
      <p class="mt-4 text-xs text-muted">The check said: {about.error}</p>
    {/if}
  </section>

  <section class="card mt-4 text-sm text-muted">
    streamrip is free software under the AGPL-3.0, built on
    <a class="link" href="https://github.com/nathom/streamrip" target="_blank" rel="noreferrer"
      >nathom/streamrip</a
    >
    (GPL-3.0). Both licence texts are in the repository.
  </section>
{/if}
