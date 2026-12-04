import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, loadCatalogs } from "./api";
import { useT } from "./i18n";
import { LanguageSwitch } from "./LanguageSwitch";
import { Brand } from "./Logo";
import { DetailPanel } from "./DetailPanel";
import { EntitySearch } from "./EntitySearch";
import { LocationPrompt } from "./LocationPrompt";
import { ManageView } from "./ManageView";
import { NearbyView } from "./NearbyView";
import { mergeSearchPage, nextPageQuery } from "./searchPagination";
import type { Role } from "./session";
import { emptyFilters, SearchView, type Filters } from "./SearchView";
import {
  forgetLocation,
  hasBeenAsked,
  readStoredLocation,
  rememberAsked,
  storeLocation,
} from "./viewerLocation";
import type {
  Catalogs,
  PanelEntry,
  FilterOptions,
  InstitutionMapPoint,
  SearchResponse,
  ViewerLocation,
} from "./types";

const noOptions: FilterOptions = {
  institutions: [],
  instrument_types: [],
  analysis_types: [],
  microorganisms: [],
  researchers: [],
  cities: [],
};

const emptyCatalogs: Catalogs = {
  institutions: [],
  instrumentTypes: [],
  analysisTypes: [],
  microorganisms: [],
  researchers: [],
  institutionInstruments: [],
  institutionAnalyses: [],
};

type View = "search" | "nearby" | "contribute";

/**
 * The app itself, as a guest or an admin sees it.
 *
 * The two differ in one way only: an admin can change the catalog. A guest has
 * no "Add & connect" tab and no Remove buttons. Hiding them is for clarity, not
 * protection: the server refuses every write that lacks the admin key.
 */
export function Workspace({
  role,
  onSignIn,
  onLeave,
}: {
  role: Role;
  onSignIn: () => void;
  onLeave: () => void;
}) {
  const t = useT();
  const canEdit = role === "admin";
  const [view, setView] = useState<View>("search");
  const [catalogs, setCatalogs] = useState<Catalogs>(emptyCatalogs);
  const [filters, setFilters] = useState<Filters>(emptyFilters);
  const [options, setOptions] = useState<FilterOptions>(noOptions);
  const [results, setResults] = useState<SearchResponse | null>(null);
  // The filters the shown results were found with, which can differ from the
  // fields while a visitor is still choosing.
  const [applied, setApplied] = useState<Filters>(emptyFilters);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  // Opening a related record pushes onto the stack, so "Back" returns to the
  // record it was reached from.
  const [detailStack, setDetailStack] = useState<PanelEntry[]>([]);
  const [mapPoints, setMapPoints] = useState<InstitutionMapPoint[]>([]);
  const [location, setLocation] = useState<ViewerLocation | null>(readStoredLocation);
  const [askingLocation, setAskingLocation] = useState(false);
  // Bumped whenever a write lands, so every derived list is recomputed and
  // not just the ones that happen to depend on the filters.
  const [dataVersion, setDataVersion] = useState(0);
  // Keep Load more visually disabled even when a newer user search completes
  // before a catalog refresh does.
  const [refreshing, setRefreshing] = useState(false);

  /**
   * Searches resolve out of order: change a filter, or press Clear, and a slow
   * earlier reply can arrive last. Only the newest request may touch the
   * results, the error or the loading flag.
   */
  const latestSearch = useRef(0);
  // Tracks only the newest request; obsolete requests must not clear this flag.
  const searchInFlight = useRef(false);
  // Only the newest overlapping catalog refresh may update data or clear the gate.
  const latestRefresh = useRef(0);
  // Prevent paging old results while a post-write catalog refresh is in flight.
  const refreshingCatalog = useRef(false);

  const runSearch = useCallback(async (nextFilters: Filters, offset = 0) => {
    const ticket = ++latestSearch.current;
    searchInFlight.current = true;
    setLoading(true);
    setError("");
    try {
      const answer = await api.search(nextFilters, offset);
      if (ticket !== latestSearch.current) return;
      if (!offset) setApplied(nextFilters);
      // A later page extends the list; a new search replaces it.
      setResults((shown) =>
        ticket === latestSearch.current ? mergeSearchPage(shown, answer, offset) : shown,
      );
    } catch (reason) {
      if (ticket !== latestSearch.current) return;
      setError(reason instanceof Error ? reason.message : t("common.searchFailed"));
    } finally {
      if (ticket === latestSearch.current) {
        searchInFlight.current = false;
        setLoading(false);
      }
    }
  }, [t]);

  // Each filter offers only values that still lead somewhere, so the options
  // are recomputed whenever a selection changes.
  useEffect(() => {
    let active = true;
    api
      .filterOptions(filters)
      .then((next) => {
        if (active) setOptions(next);
      })
      .catch(() => {
        /* Leave the previous options in place; the search reports failures. */
      });
    return () => {
      active = false;
    };
  }, [
    filters.institution_ids,
    filters.city,
    filters.instrument_type_ids,
    filters.analysis_type_ids,
    filters.microorganism_ids,
    filters.researcher_ids,
    dataVersion,
  ]);

  const refresh = useCallback(async () => {
    const refreshTicket = ++latestRefresh.current;
    // An older catalog refresh must not replace a search submitted while it loaded.
    const searchAtStart = latestSearch.current;
    refreshingCatalog.current = true;
    setRefreshing(true);
    setLoading(true);
    try {
      const [loaded, points] = await Promise.all([loadCatalogs(canEdit), api.mapInstitutions()]);
      // A later write started another refresh: ignore this older snapshot.
      if (refreshTicket !== latestRefresh.current) return;
      setCatalogs(loaded);
      setMapPoints(points);
      setDataVersion((count) => count + 1);
      // Refresh the submitted search, not unsubmitted edits in the filter fields.
      if (latestSearch.current === searchAtStart) await runSearch(applied);
    } catch (reason) {
      if (refreshTicket !== latestRefresh.current) return;
      // Catalog failures must remain visible even if a newer search started.
      setError(reason instanceof Error ? reason.message : t("common.apiUnavailable"));
      // An earlier refresh may still be searching. It owns the loading flag
      // until its request settles; otherwise paging could append to stale data.
      if (latestSearch.current === searchAtStart && !searchInFlight.current) {
        setLoading(false);
      }
    } finally {
      if (refreshTicket === latestRefresh.current) {
        refreshingCatalog.current = false;
        setRefreshing(false);
      }
    }
  }, [applied, canEdit, runSearch, t]);

  useEffect(() => {
    void refresh();
    // The initial load must not re-run when the filters change.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const updateFilter = (name: keyof Filters, value: string) => {
    setFilters((current) => ({ ...current, [name]: value }));
  };

  const removeFilter = (name: keyof Filters) => {
    const next = { ...filters, [name]: "" };
    setFilters(next);
    void runSearch(next);
  };

  /** The catalog name behind a filter value, for the chips above the results. */
  const filterLabel = (name: keyof Filters, id: number): string => {
    const named = (items: { id: number; name: string }[]) =>
      items.find((item) => item.id === id)?.name;
    const found =
      name === "institution_ids"
        ? named(catalogs.institutions)
        : name === "instrument_type_ids"
          ? named(catalogs.instrumentTypes)
          : name === "analysis_type_ids"
            ? named(catalogs.analysisTypes)
            : name === "microorganism_ids"
              ? catalogs.microorganisms.find((item) => item.id === id)?.scientific_name
              : catalogs.researchers.find((item) => item.id === id)?.full_name;
    return found ?? `#${id}`;
  };

  // The institutions the last filtered search found, for marking on the map.
  // Without any filter every institution "matches", so nothing is marked.
  const matching = useMemo(
    () =>
      results && Object.values(applied).some(Boolean)
        ? new Set(results.institution_ids ?? [])
        : null,
    [results, applied],
  );

  const clear = () => {
    setFilters(emptyFilters);
    void runSearch(emptyFilters);
  };

  /**
   * Asked the first time the visitor opens "Near me", which is the only view
   * that needs the answer, and never on merely opening the site. Declining is
   * remembered, so the tab stops asking and offers its own button instead.
   */
  const showNearby = () => {
    setView("nearby");
    if (!readStoredLocation() && !hasBeenAsked()) setAskingLocation(true);
  };

  const acceptLocation = (shared: ViewerLocation) => {
    setLocation(shared);
    storeLocation(shared);
    rememberAsked();
    setAskingLocation(false);
    setView("nearby");
  };

  const declineLocation = () => {
    rememberAsked();
    setAskingLocation(false);
  };

  const forget = () => {
    setLocation(null);
    forgetLocation();
  };

  const openDetail = (entry: PanelEntry) => setDetailStack((current) => [...current, entry]);
  // A form that created a record gives its page over to that record.
  const replaceDetail = (entry: PanelEntry) =>
    setDetailStack((current) => [...current.slice(0, -1), entry]);
  const closeDetail = useCallback(() => setDetailStack([]), []);
  // A short message outliving the panel, such as what a deletion took with it.
  const [toast, setToast] = useState("");
  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(""), 7000);
    return () => window.clearTimeout(timer);
  }, [toast]);
  const backDetail = () => setDetailStack((current) => current.slice(0, -1));

  return (
    <main>
      <header className="workspace-head">
        <Brand
          onHome={
            // A guest goes back to the start page, as "Start page" does. For an
            // admin that would mean signing out, so the logo only returns to
            // the first view instead.
            canEdit
              ? () => {
                  setView("search");
                  window.scrollTo(0, 0);
                }
              : onLeave
          }
        />
        <div className={canEdit ? "session-bar admin" : "session-bar"}>
          {canEdit ? (
            <>
              <p>
                <strong>{t("workspace.admin")}</strong> {t("workspace.adminNote")}
              </p>
              <button type="button" className="secondary" onClick={onLeave}>
                {t("workspace.signOut")}
              </button>
            </>
          ) : (
            <>
              <p>
                <strong>{t("workspace.guest")}</strong> {t("workspace.guestNote")}
              </p>
              <button type="button" className="secondary" onClick={onSignIn}>
                {t("workspace.signIn")}
              </button>
              <button type="button" className="link-button" onClick={onLeave}>
                {t("workspace.startPage")}
              </button>
            </>
          )}
          <LanguageSwitch />
        </div>
      </header>

      <nav className="tabs" aria-label={t("workspace.views")}>
        <button
          type="button"
          className={view === "search" ? "tab active" : "tab"}
          onClick={() => setView("search")}
        >
          {t("workspace.tab.search")}
        </button>
        <button
          type="button"
          className={view === "nearby" ? "tab active" : "tab"}
          onClick={showNearby}
        >
          {t("workspace.tab.nearby")}
        </button>
        {canEdit && (
          <button
            type="button"
            className={view === "contribute" ? "tab active" : "tab"}
            onClick={() => setView("contribute")}
          >
            {t("workspace.tab.contribute")}
          </button>
        )}
      </nav>

      <EntitySearch onOpen={openDetail} />

      {view === "search" ? (
        <SearchView
          options={canEdit ? {
            ...options,
            microorganisms: [...new Map([
              ...options.microorganisms,
              ...catalogs.microorganisms.map(o => ({ id: o.id, label: o.scientific_name })),
            ].map(o => [o.id, o] as const)).values()],
          } : options}
          filters={filters}
          onFilterChange={updateFilter}
          onSearch={() => void runSearch(filters)}
          onLoadMore={() => {
            if (refreshingCatalog.current || searchInFlight.current) return;
            const page = nextPageQuery(applied, results);
            if (page) void runSearch(page.filters, page.offset);
          }}
          onClear={clear}
          applied={applied}
          onRemoveFilter={removeFilter}
          filterLabel={filterLabel}
          onOpen={openDetail}
          results={results}
          loading={loading || refreshing}
          error={error}
        />
      ) : view === "nearby" ? (
        <NearbyView
          location={location}
          institutions={mapPoints}
          matching={matching}
          onOpen={openDetail}
          onAsk={() => setAskingLocation(true)}
          onForget={forget}
        />
      ) : canEdit ? (
        <ManageView onOpen={openDetail} />
      ) : null}

      {askingLocation && (
        <LocationPrompt onShare={acceptLocation} onDismiss={declineLocation} />
      )}

      <DetailPanel
        stack={detailStack}
        catalogs={catalogs}
        onOpen={openDetail}
        onReplace={replaceDetail}
        onStack={setDetailStack}
        onToast={setToast}
        onBack={backDetail}
        onClose={closeDetail}
        onChanged={() => void refresh()}
        canEdit={canEdit}
      />

      {toast && (
        <p className="toast" role="status">
          {toast}
          <button type="button" className="link-button" onClick={() => setToast("")}>
            ✕
          </button>
        </p>
      )}
    </main>
  );
}
