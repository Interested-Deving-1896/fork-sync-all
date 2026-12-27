import {PackageRepo} from '@/lib/types';
import {getPkgverWithoutBuildnum} from '@/lib/utils';

type SourceUrlInput = {
  pkg_base: null | string;
  pkg_name: string;
  pkg_version: string;
  repo_name: string;
};

type GitTreeItem = {path?: string; type?: string};

const pkgbuildRepos = (import.meta.env.VITE_PKGBUILD_REPOS ?? '')
  .split(',')
  .map((value: string) => value.trim())
  .filter(Boolean);

async function fetchPkgbuildMap(owner: string, repo: string): Promise<Record<string, string>> {
  const url = `https://api.github.com/repos/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/git/trees/master?recursive=1`;
  try {
    const response = await fetch(url, {
      headers: {
        Accept: 'application/vnd.github+json',
        'User-Agent': 'infra-dashboard/public-dashboard',
        'X-GitHub-Api-Version': '2022-11-28',
      },
      signal: AbortSignal.timeout(10000),
    });
    if (!response.ok) return {};
    const payload = await response.json() as {tree?: GitTreeItem[]};
    return (payload.tree ?? [])
      .filter(item => item.type === 'blob' && item.path?.endsWith('/PKGBUILD'))
      .map(item => item.path!.replace(/\/PKGBUILD$/, ''))
      .reduce((result, path) => {
        const packageName = path.split('/').pop();
        if (packageName) result[packageName] = path;
        return result;
      }, {} as Record<string, string>);
  } catch {
    return {};
  }
}

async function isAurPackage(packageName: string): Promise<boolean> {
  const url = new URL('https://aur.archlinux.org/rpc/v5/info');
  url.searchParams.append('arg[]', packageName);
  try {
    const response = await fetch(url, {
      headers: {'User-Agent': 'infra-dashboard/public-dashboard'},
      signal: AbortSignal.timeout(10000),
    });
    if (!response.ok) return false;
    const payload = await response.json() as {results?: Array<{Name?: string}>};
    return payload.results?.some(result => result.Name === packageName) ?? false;
  } catch {
    return false;
  }
}

/** Client-safe source URL lookup. Uses public read APIs only; no Redis or credentials. */
export async function getSourceUrl(pkg: SourceUrlInput): Promise<null | string> {
  const isArch = [PackageRepo.CORE, PackageRepo.EXTRA].some(needle =>
    pkg.repo_name.includes(needle)
  );
  if (isArch) {
    if (!pkg.pkg_base) return null;
    const version = getPkgverWithoutBuildnum(pkg.pkg_version).replace(':', '-');
    return `https://gitlab.archlinux.org/archlinux/packaging/packages/${pkg.pkg_base}/-/tree/${version}`;
  }

  for (const [index, ownerRepo] of pkgbuildRepos.entries()) {
    const [owner, repo] = ownerRepo.split('/');
    if (!owner || !repo) continue;
    const paths = await fetchPkgbuildMap(owner, repo);
    const match = index === 0
      ? Object.entries(paths)
          .filter(([name]) => pkg.pkg_name.startsWith(name))
          .sort(([a], [b]) => b.length - a.length)[0]?.[1]
      : paths[pkg.pkg_name];
    if (match) return `https://github.com/${owner}/${repo}/tree/master/${match}`;
  }

  if (await isAurPackage(pkg.pkg_name)) {
    return `https://aur.archlinux.org/cgit/aur.git/tree/?h=${pkg.pkg_name}`;
  }
  return null;
}
