const dns = require("node:dns");
const originalLookup = dns.lookup.bind(dns);

dns.lookup = (hostname, options, callback) => {
  let lookupOptions = options;
  let done = callback;
  if (typeof lookupOptions === "function") {
    done = lookupOptions;
    lookupOptions = {};
  }
  if (String(hostname).toLowerCase() !== "localhost" || typeof done !== "function") {
    return originalLookup(hostname, options, callback);
  }
  process.nextTick(() => {
    if (lookupOptions && lookupOptions.all) {
      done(null, [{ address: "127.0.0.1", family: 4 }]);
      return;
    }
    done(null, "127.0.0.1", 4);
  });
};
