/**
 * Extracts AA Control Room's complete command/attribute schema from a live,
 * authenticated editor session and triggers a browser download.
 *
 * How to run:
 *   1. Log into Control Room in your own browser (credentials never touch
 *      this script or any assistant).
 *   2. Open Automation -> Create -> API Task (doesn't need to be saved).
 *   3. In the editor, add any single action from the palette (e.g. Database
 *      -> Insert/Update/Delete) so the Action Details form is showing.
 *   4. Run this entire script in the page's JS console (or via an
 *      automated browser tool's javascript-execution capability).
 *   5. The browser downloads `aa_full_command_schema.json` to your normal
 *      Downloads folder. Move/copy it to `reference/aa_full_command_schema.json`
 *      in this repo, then run:
 *        python scripts/build_catalog.py --schema reference/aa_full_command_schema.json --out catalog/
 *
 * Re-run this whenever packages are enabled/disabled/upgraded in the target
 * Control Room -- the extraction reflects only currently-enabled packages.
 */
(function extractAASchema() {
  function findFiberKey(el) {
    return Object.keys(el).find(
      (k) => k.startsWith("__reactFiber$") || k.startsWith("__reactInternalInstance$")
    );
  }

  // Any leaf element in the currently-open action's details form works as
  // the starting point -- we just need any node whose React fiber ancestry
  // includes the component carrying commandMap/commandGroups/commandProperties.
  const candidates = Array.from(document.querySelectorAll("label, span, div")).filter(
    (el) => el.children.length === 0 && el.textContent.trim().length > 0
  );

  let props = null;
  for (const el of candidates) {
    const key = findFiberKey(el);
    if (!key) continue;
    let node = el[key];
    let hops = 0;
    while (node && hops < 30) {
      if (node.memoizedProps && node.memoizedProps.commandMap) {
        props = node.memoizedProps;
        break;
      }
      node = node.return;
      hops++;
    }
    if (props) break;
  }

  if (!props) {
    console.error(
      "Could not find commandMap in the React tree. Make sure an action's " +
        "details form is visible (add any action to a new API Task first)."
    );
    return;
  }

  const payload = {
    commandGroups: props.commandGroups,
    commandProperties: props.commandProperties,
    commandMap: props.commandMap,
  };

  const blob = new Blob([JSON.stringify(payload)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "aa_full_command_schema.json";
  document.body.appendChild(a);
  a.click();
  a.remove();
  // The download has already been initiated by click(), so the blob URL can be
  // released immediately -- otherwise it leaks for the life of the document.
  URL.revokeObjectURL(url);

  console.log(
    `Downloaded aa_full_command_schema.json -- ${Object.keys(payload.commandMap).length} commands, ` +
      `${payload.commandGroups.length} packages, ${blob.size} bytes.`
  );
})();
