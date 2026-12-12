const decode = (value) => {
  const normalized = value.replace(/-/g, "+").replace(/_/g, "/");
  const binary = atob(normalized + "=".repeat((4 - normalized.length % 4) % 4));
  return Uint8Array.from(binary, (c) => c.charCodeAt(0));
};
const encode = (value) => {
  const bytes = new Uint8Array(value);
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
};
const requireBrowser = () => {
  if (!globalThis.isSecureContext || !globalThis.navigator?.credentials) {
    throw new Error("Passkeys require a secure context and WebAuthn-capable browser");
  }
};
const serialize = (credential, kind) => {
  if (!credential) throw new Error("The authenticator did not return a credential");
  const response = credential.response;
  const common = { id: credential.id, rawId: encode(credential.rawId), type: credential.type };
  if (kind === "registration") {
    return { ...common, response: {
      clientDataJSON: encode(response.clientDataJSON),
      attestationObject: encode(response.attestationObject),
      transports: typeof response.getTransports === "function" ? response.getTransports() : []
    }};
  }
  return { ...common, response: {
    clientDataJSON: encode(response.clientDataJSON),
    authenticatorData: encode(response.authenticatorData),
    signature: encode(response.signature),
    userHandle: response.userHandle ? encode(response.userHandle) : null
  }};
};
export async function createPasskey(publicKeyOptions) {
  requireBrowser();
  const publicKey = {
    ...publicKeyOptions,
    challenge: decode(publicKeyOptions.challenge),
    user: { ...publicKeyOptions.user, id: decode(publicKeyOptions.user.id) },
    excludeCredentials: (publicKeyOptions.excludeCredentials || []).map((item) => ({ ...item, id: decode(item.id) })),
    authenticatorSelection: { ...publicKeyOptions.authenticatorSelection, userVerification: "required", residentKey: "required" }
  };
  return serialize(await navigator.credentials.create({ publicKey }), "registration");
}
export async function getPasskey(publicKeyOptions) {
  requireBrowser();
  const publicKey = {
    ...publicKeyOptions,
    challenge: decode(publicKeyOptions.challenge),
    allowCredentials: (publicKeyOptions.allowCredentials || []).map((item) => ({ ...item, id: decode(item.id) })),
    userVerification: "required"
  };
  return serialize(await navigator.credentials.get({ publicKey }), "authentication");
}
