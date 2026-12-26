import { useEffect, useRef } from "react";
import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { plural, salaryText, signed } from "./format.js";
import { num, t } from "./i18n.js";
import {
  addDataLayers, BG, buildColumns, buildGrowth, buildIcons, buildPlaces, covers, HIRING, ICONS_FROM, LAYOFF, NIGHT_EDGE, roomAround, showMode, SWARM_ZOOM,
} from "./mapLayers.js";
import { bestView, darkness, globeZoom, horizonCos, sunAt } from "./globe.js";
import { groupByCompany, nearestSpot, placeName, spotName } from "./place.js";
import { iconPath, ROLES } from "./roles.js";

// Free vector tiles without a key (openfreemap.org). MapLibre adds the
// attribution.
const MAP_STYLE = "https://tiles.openfreemap.org/styles/liberty";
// North America with Europe at the edge: most of the jobs are there.
const START = { center: [-62, 38], flat: { center: [-31, 32] } };
const FLAT = "pulsemap.flat"; // localStorage: this visitor prefers the flat map
const remembersFlat = () => { try { return localStorage.getItem(FLAT) === "1"; } catch { return false; } };
const rememberFlat = (flat) => { try { localStorage.setItem(FLAT, flat ? "1" : "0"); } catch { /* private window */ } };
const world = (width, height) => (remembersFlat()
  ? { ...START.flat, zoom: width > 760 ? Math.min(2.4, Math.log2(width / 512)) : 0.9 }
  : { center: START.center, zoom: globeZoom(width, height, START.center[1]) });

/** The shadow of the night as a picture of the whole world. */
function paintNight(time) {
  const size = 256;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  const c = canvas.getContext("2d");
  const image = c.createImageData(size, size);
  const sun = sunAt(time);
  for (let y = 0; y < size; y++) {
    const lat = (Math.atan(Math.sinh(Math.PI * (1 - (2 * (y + 0.5)) / size))) * 180) / Math.PI;
    for (let x = 0; x < size; x++) {
      image.data[(y * size + x) * 4 + 3] = 125 * darkness(lat, ((x + 0.5) / size) * 360 - 180, sun); // black, more or less of it
    }
  }
  c.putImageData(image, 0, 0);
  return canvas.toDataURL();
}

/**
 * OpenFreeMap has only light styles, so the loaded one is repainted dark.
 * Each layer on its own: one that an upstream change renamed must not leave
 * the map half repainted.
 */
function applyDarkBasemap(map) {
  const has = (id, ...words) => words.some((w) => id.includes(w));
  for (const { id = "", type } of map.getStyle().layers || []) {
    try {
      if (type === "background") {
        map.setPaintProperty(id, "background-color", "#1b2530");
      } else if (type === "fill") {
        let color = "#1b2530";
        let opacity = 1;
        if (has(id, "water", "ocean", "sea", "river", "lake")) color = "#0b131d";
        else if (has(id, "building")) { color = "#1a232d"; opacity = 0.5; }
        else if (has(id, "sand", "beach")) color = "#1a1a16";
        // Texture only: these cover whole countries at low zoom.
        else if (has(id, "park", "wood", "forest", "grass", "golf", "landcover")) { color = "#1d2a27"; opacity = 0.35; }
        map.setPaintProperty(id, "fill-color", color);
        map.setPaintProperty(id, "fill-opacity", opacity);
        map.setPaintProperty(id, "fill-antialias", false); // draws an outline around every wood
      } else if (type === "line") {
        let color = "#26313d";
        if (has(id, "motorway", "trunk")) color = "#2c3643";
        else if (has(id, "primary", "secondary")) color = "#252f3a";
        else if (has(id, "water", "river")) color = "#0d1621";
        else if (has(id, "boundary", "admin")) color = "#445364";
        map.setPaintProperty(id, "line-color", color);
      } else if (type === "symbol") {
        map.setPaintProperty(id, "text-color", "#8593a1");
        map.setPaintProperty(id, "text-halo-color", BG);
        map.setPaintProperty(id, "text-halo-width", 1.4);
        map.setPaintProperty(id, "icon-opacity", 0); // drawn for a light map
      } else if (type === "raster") {
        map.setPaintProperty(id, "raster-opacity", 0); // light relief shading
      }
    } catch {
      /* a layer without this property */
    }
  }
}

/** Paint the role icons once; the map then refers to them by name. */
function addIcons(map) {
  const ratio = 2;
  const size = 26;
  for (const name of [...Object.keys(ROLES), "layoff"]) {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = size * ratio;
    const c = canvas.getContext("2d");
    c.scale(ratio, ratio);
    c.beginPath();
    c.arc(size / 2, size / 2, size / 2 - 1.5, 0, 2 * Math.PI);
    c.fillStyle = name === "layoff" ? LAYOFF : HIRING;
    c.fill();
    c.strokeStyle = BG;
    c.lineWidth = 1.5;
    c.stroke();
    c.translate(5.6, 5.6);
    c.scale(14.8 / 24, 14.8 / 24);
    c.lineWidth = 3;
    c.lineCap = c.lineJoin = "round";
    c.stroke(new Path2D(iconPath(name)));
    map.addImage(name, c.getImageData(0, 0, canvas.width, canvas.height), { pixelRatio: ratio });
  }
}

const line = (className, text) => {
  const el = document.createElement("span");
  el.className = className;
  el.textContent = text; // never innerHTML: titles come from other sites
  return el;
};

function eventTip(e) {
  return [
    line(`tip-kind ${e.kind === "hiring" ? "kind-hiring" : "kind-layoff"}`, e.kind === "hiring" ? t("open job") : t("Layoff").toLowerCase()),
    line("tip-company", e.company),
    line("tip-sub", [e.title, placeName(e)].filter(Boolean).join(" · ")),
    salaryText(e) && line("tip-pay", salaryText(e)),
  ];
}

function spotTip(spot) {
  if (!spot.events.length) return [line("tip-company", countTip(spot))]; // the first picture knows only numbers
  const top = groupByCompany(spot.events).slice(0, 3).map((g) => g.company).join(", ");
  return [
    line("tip-company", spotName(spot.events)),
    line("tip-sub", countTip(spot)),
    line("tip-sub", top),
    spot.approximate && line("tip-approx", t("Only the area is known; the circle is at its centre.")),
  ];
}

const growthTip = (name, r) => [
  line("tip-company", name),
  line("tip-sub", t("{net} jobs: {opened} opened, {closed} taken down", { net: signed(r.net), opened: num(r.opened), closed: num(r.closed) })),
  r.people_in_notices > 0 && line("tip-sub", t("People in layoff notices: {n}", { n: num(r.people_in_notices) })),
];

const ARRIVAL_GAP = 160; // ms between two new jobs lighting up

const countTip = ({ jobs, layoffs }) =>
  [jobs && plural(jobs, "open job"), layoffs && plural(layoffs, "layoff")].filter(Boolean).join(" · ");

const GLOBE_UNTIL = 8; // closer than this the horizon is far outside the screen

export default function MapView({
  events, spots, positions, now, focus, selected, ping, arrivals, replaying, columns, growth, initialView, onSelectEvent, onSelectPlace, onViewportChange,
}) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const tooltipRef = useRef(null);
  const readyRef = useRef(false);

  // The map's handlers are registered once; they read the latest props here.
  const latest = useRef({});
  latest.current = { columns, growth, events, spots, positions, now, onSelectEvent, onSelectPlace, onViewportChange };

  // Icons exist only for the part of the world on the screen and around it.
  const iconsIn = useRef(null);
  function drawIcons(anew) {
    const map = mapRef.current;
    if (!readyRef.current) return;
    if (map.getZoom() < ICONS_FROM) {
      if (iconsIn.current) map.getSource("icons").setData({ type: "FeatureCollection", features: [] });
      iconsIn.current = null;
      return;
    }
    const b = map.getBounds();
    const box = [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()];
    if (!anew && covers(iconsIn.current, box)) return;
    iconsIn.current = roomAround(box);
    const { spots: places, positions: at, now: time } = latest.current;
    map.getSource("icons").setData(buildIcons(places, at, time, iconsIn.current));
  }

  // Not map.isStyleLoaded(): that is false whenever anything is loading, for
  // example during a flight, while "style.load" fires only once. Data arriving at
  // such a moment would wait for an event that never comes.
  function whenReady(apply) {
    if (readyRef.current) apply();
    else mapRef.current.once("style.load", apply);
  }

  useEffect(() => {
    const map = new maplibregl.Map({
      container: containerRef.current,
      style: MAP_STYLE,
      ...(initialView || world(window.innerWidth, window.innerHeight)),
      minZoom: 0.5,
      attributionControl: { compact: true },
      dragRotate: false,
      pitchWithRotate: false,
    });
    mapRef.current = map;
    map.touchZoomRotate.disableRotation();
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "bottom-right");
    map.addControl(new maplibregl.GlobeControl(), "bottom-right");
    map.addControl(new maplibregl.GeolocateControl({ fitBoundsOptions: { maxZoom: 9 } }), "bottom-right");

    let moveTimer = null;
    const reportViewport = () => {
      clearTimeout(moveTimer);
      moveTimer = setTimeout(() => {
        const b = map.getBounds();
        const { lat, lng } = map.getCenter();
        const globe = map.getProjection()?.type === "globe" && map.getZoom() < GLOBE_UNTIL;
        latest.current.onViewportChange({
          bbox: [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()], center: map.getCenter(), zoom: map.getZoom(),
          horizon: globe ? { lat, lon: lng, cos: horizonCos({ lat, zoom: map.getZoom(), height: map.getContainer().clientHeight }) } : null,
        });
      }, 200);
    };
    map.on("moveend", reportViewport);
    map.on("move", () => drawIcons());
    map.on("zoomend", () => {
      if (!readyRef.current || !latest.current.columns) return;
      map.getSource("columns").setData(buildColumns(latest.current.spots, map.getZoom()));
    });

    const showTip = (at, parts) => {
      const el = tooltipRef.current;
      el.replaceChildren(...parts.filter(Boolean));
      el.style.display = "flex";
      // Flip near the right and bottom edges, or the tip would be cut off.
      const { clientWidth, clientHeight } = map.getCanvas();
      const flipX = at.x > clientWidth - 260;
      const flipY = at.y > clientHeight - 130;
      el.style.left = `${at.x + (flipX ? -14 : 14)}px`;
      el.style.top = `${at.y + (flipY ? -14 : 14)}px`;
      el.style.transform = `translate(${flipX ? "-100%" : "0"}, ${flipY ? "-100%" : "0"})`;
    };
    const find = (id) => latest.current.events.find((e) => e.id === id);

    map.on("projectiontransition", () => {
      if (!readyRef.current) return;
      rememberFlat(map.getProjection()?.type === "mercator");
      reportViewport();
    });

    map.once("style.load", () => {
      map.setProjection({ type: remembersFlat() ? "mercator" : "globe" });
      map.setSky({ "atmosphere-blend": ["interpolate", ["linear"], ["zoom"], 0, 0.3, 4, 0.2, 6, 0] });
      reportViewport();
      applyDarkBasemap(map);
      addIcons(map);
      // Icons go below the names of towns, which must stay readable.
      addDataLayers(map, map.getStyle().layers.find((l) => l.type === "symbol")?.id);
      readyRef.current = true;

      const layers = ["growth", "icons", "columns", "bubbles", "areas"]; // the first hit wins
      const hit = (at) => {
        const found = map.queryRenderedFeatures(at, { layers });
        return layers.map((id) => found.find((f) => f.layer.id === id)).find(Boolean);
      };

      map.on("mousemove", (e) => {
        const f = hit(e.point);
        map.getCanvas().style.cursor = f ? "pointer" : "";
        if (!f) {
          tooltipRef.current.style.display = "none";
        } else if (f.layer.id === "growth") {
          const city = !f.properties.cluster && latest.current.growth?.[f.properties.index];
          showTip(e.point, growthTip(city ? city.name : plural(f.properties.point_count, "place"), city || f.properties));
        } else if (f.layer.id === "icons") {
          const event = find(f.properties.id);
          if (event) showTip(e.point, eventTip(event));
        } else if (f.layer.id === "columns" && f.properties.places > 1) {
          const spot = latest.current.spots[f.properties.index];
          if (spot) showTip(e.point, [line("tip-company", t("around {place}", { place: spotName(spot.events) })), line("tip-sub", countTip(f.properties))]);
        } else if (f.properties.cluster) {
          showTip(e.point, [line("tip-company", countTip(f.properties)),
            line("tip-sub", t("{places} close together. Click to zoom in.", { places: plural(f.properties.point_count, "place") }))]);
        } else {
          const spot = latest.current.spots[f.properties.index];
          if (spot) showTip(e.point, spotTip(spot));
        }
      });
      map.on("mouseout", () => { tooltipRef.current.style.display = "none"; });

      map.on("click", (e) => {
        const f = hit(e.point);
        if (!f) return;
        if (f.layer.id === "growth" && !f.properties.cluster) {
          const city = latest.current.growth?.[f.properties.index];
          const spot = city && nearestSpot(latest.current.spots, city);
          if (spot) latest.current.onSelectPlace(spot);
        } else if (f.layer.id === "icons") {
          const event = find(f.properties.id);
          if (event) latest.current.onSelectEvent(event);
        } else if (f.layer.id === "columns" && f.properties.places > 1) {
          const spot = latest.current.spots[f.properties.index];
          if (spot) map.easeTo({ center: [spot.lon, spot.lat], zoom: Math.min(map.getZoom() + 2, SWARM_ZOOM + 0.6) });
        } else if (f.properties.cluster) {
          // A promise since MapLibre 4; a callback is ignored without a word.
          map.getSource(f.layer.id === "growth" ? "growth" : "cities").getClusterExpansionZoom(f.properties.cluster_id)
            .then((zoom) => map.easeTo({ center: f.geometry.coordinates, zoom: Math.min(zoom + 0.3, SWARM_ZOOM + 0.6) }))
            .catch(() => {}); // the data changed after the click
        } else {
          const spot = latest.current.spots[f.properties.index];
          if (spot) latest.current.onSelectPlace(spot);
        }
      });
    });

    return () => {
      readyRef.current = false;
      clearTimeout(moveTimer);
      map.remove();
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    whenReady(() => {
      for (const [id, data] of Object.entries(buildPlaces(spots))) map.getSource(id)?.setData(data);
    });
  }, [spots]);
  useEffect(() => whenReady(() => drawIcons(true)), [spots, positions, now]);

  // Columns are seen from the side, and the map may then be turned.
  const tilted = useRef(false);
  useEffect(() => {
    const map = mapRef.current;
    whenReady(() => {
      map.getSource("columns").setData(buildColumns(columns ? spots : [], map.getZoom()));
      if (tilted.current === columns) return;
      tilted.current = columns;
      map.dragRotate[columns ? "enable" : "disable"]();
      map.touchZoomRotate[columns ? "enableRotation" : "disableRotation"]();
      map.touchPitch[columns ? "enable" : "disable"]();
      map.easeTo({ pitch: columns ? tilt(map) : 0, bearing: 0, duration: 900 });
    });
  }, [spots, columns]);

  useEffect(() => {
    const map = mapRef.current;
    whenReady(() => {
      map.getSource("growth").setData(buildGrowth(growth || []));
      showMode(map, growth ? "growth" : columns ? "columns" : "places");
      tooltipRef.current.style.display = "none";
    });
  }, [growth, columns]);

  // Night moves by a quarter of a degree a minute. A replay is about other days.
  useEffect(() => {
    const map = mapRef.current;
    const paint = () => whenReady(() => {
      map.setLayoutProperty("night", "visibility", replaying ? "none" : "visible");
      if (!replaying) map.getSource("night").updateImage({ url: paintNight(Date.now()) });
    });
    paint();
    const timer = setInterval(paint, 5 * 60_000);
    return () => clearInterval(timer);
  }, [replaying]);

  // Jobs that were not there before light up one after another.
  useEffect(() => {
    const markers = [];
    const timers = (arrivals || []).map((e, i) => setTimeout(() => {
      const element = document.createElement("div");
      element.className = "map-marker map-marker-arrival";
      const marker = new maplibregl.Marker({ element, opacityWhenCovered: 0 })
        .setLngLat(latest.current.positions.get(e.id) || [e.lon, e.lat]).addTo(mapRef.current);
      markers.push(marker);
      timers.push(setTimeout(() => marker.remove(), 2600));
    }, i * ARRIVAL_GAP));
    return () => { timers.forEach(clearTimeout); markers.forEach((m) => m.remove()); };
  }, [arrivals]);

  // Fly to a selection. A new object each time, so that choosing the same
  // company again flies there again.
  useEffect(() => {
    if (!focus?.points.length) return;
    const map = mapRef.current;
    const side = map.getContainer().clientWidth > 1000 ? 340 : 40;
    const bounds = focus.points.reduce(
      (b, p) => b.extend(p), new maplibregl.LngLatBounds(focus.points[0], focus.points[0]));
    if (bounds.getEast() - bounds.getWest() > 120) {
      const center = bestView(focus.points);
      map.flyTo({ center, zoom: globeZoom(window.innerWidth, window.innerHeight, center[1]), essential: true });
      return;
    }
    // On a phone the card covers the lower half.
    const { clientWidth, clientHeight } = map.getContainer();
    const bottom = focus.card && clientWidth <= 760 ? clientHeight * 0.58 : 110;
    map.fitBounds(bounds, {
      padding: { top: 90, bottom, left: side, right: side }, maxZoom: focus.zoom ?? 9, essential: true,
    });
  }, [focus]);

  useMarker(mapRef, selected && (positions.get(selected.id) || [selected.lon, selected.lat]),
    `map-marker map-marker-selected ${selected?.kind === "layoff" ? "map-marker-red" : ""}`);
  useMarker(mapRef, ping && (positions.get(ping.id) || [ping.lon, ping.lat]),
    `map-marker map-marker-ping ${ping?.kind === "layoff" ? "map-marker-red" : ""}`, ping?.id);

  return (
    <>
      <div ref={containerRef} className="map" />
      <div ref={tooltipRef} className="map-tooltip" style={{ display: "none" }} />
    </>
  );
}

// Tilted far, a whole globe sinks out of the picture.
const tilt = (map) => (map.getZoom() < 3.5 ? 22 : 50);

/** A ring drawn by CSS on top of the map, at `at` or nowhere. */
function useMarker(mapRef, at, className, key) {
  const [lon, lat] = at || [];
  useEffect(() => {
    if (lon === undefined) return undefined;
    const element = document.createElement("div");
    element.className = className;
    const marker = new maplibregl.Marker({ element, opacityWhenCovered: 0 }).setLngLat([lon, lat]).addTo(mapRef.current);
    return () => marker.remove();
  }, [lon, lat, className, key]);
}
