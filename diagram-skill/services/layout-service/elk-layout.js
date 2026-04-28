#!/usr/bin/env node
/**
 * ELK Layout Service
 *
 * Reads graph JSON from stdin and outputs positioned nodes/edges as JSON.
 */

const ELK = require('elkjs');

function toElkDirection(rankdir) {
  if (rankdir === 'TB') return 'DOWN';
  if (rankdir === 'BT') return 'UP';
  if (rankdir === 'RL') return 'LEFT';
  return 'RIGHT';
}

function buildElkGraph(input) {
  const config = input.config || {};
  const nodesep = config.nodesep || 70;
  const ranksep = config.ranksep || 110;
  const targetAspect = config.target_aspect || 1.8;
  const wrapStrategy = config.wrap_strategy || 'MULTI_EDGE';
  const wrapEdgeSpacing = config.wrap_edge_spacing || 20;
  const thoroughness = config.thoroughness || 7;

  return {
    id: 'root',
    layoutOptions: {
      'elk.algorithm': 'layered',
      'elk.direction': toElkDirection(config.rankdir || 'LR'),
      'elk.aspectRatio': String(targetAspect),
      'elk.spacing.nodeNode': String(nodesep),
      'elk.layered.spacing.nodeNodeBetweenLayers': String(ranksep),
      'elk.layered.nodePlacement.strategy': 'NETWORK_SIMPLEX',
      'elk.layered.crossingMinimization.strategy': 'LAYER_SWEEP',
      'elk.layered.wrapping.strategy': String(wrapStrategy),
      'elk.layered.wrapping.additionalEdgeSpacing': String(wrapEdgeSpacing),
      'elk.layered.thoroughness': String(thoroughness),
      'elk.edgeRouting': 'ORTHOGONAL',
    },
    children: (input.nodes || []).map((n) => ({
      id: n.id,
      width: n.width || 140,
      height: n.height || 48,
    })),
    edges: (input.edges || []).map((e) => ({
      id: e.id,
      sources: [e.source],
      targets: [e.target],
    })),
  };
}

function edgePointsFromSections(sections) {
  const pts = [];
  for (const sec of sections || []) {
    if (sec.startPoint) {
      pts.push([Math.round(sec.startPoint.x), Math.round(sec.startPoint.y)]);
    }
    for (const bend of sec.bendPoints || []) {
      pts.push([Math.round(bend.x), Math.round(bend.y)]);
    }
    if (sec.endPoint) {
      pts.push([Math.round(sec.endPoint.x), Math.round(sec.endPoint.y)]);
    }
  }
  return pts;
}

async function layoutGraph(input) {
  const elk = new ELK();
  const graph = buildElkGraph(input);
  const laid = await elk.layout(graph);

  const nodeMap = new Map();
  for (const n of laid.children || []) {
    nodeMap.set(n.id, {
      id: n.id,
      x: Math.round(n.x || 0),
      y: Math.round(n.y || 0),
      width: Math.round(n.width || 0),
      height: Math.round(n.height || 0),
    });
  }

  const inputEdges = input.edges || [];
  const edges = [];
  for (const e of laid.edges || []) {
    const original = inputEdges.find((ie) => ie.id === e.id)
      || inputEdges.find((ie) => ie.source === e.sources?.[0] && ie.target === e.targets?.[0]);

    edges.push({
      id: e.id || `${e.sources?.[0]}-${e.targets?.[0]}`,
      type: original?.type || '',
      source: e.sources?.[0],
      target: e.targets?.[0],
      route_points: edgePointsFromSections(e.sections),
    });
  }

  return {
    nodes: Array.from(nodeMap.values()),
    edges,
  };
}

let input = '';
process.stdin.on('data', (chunk) => {
  input += chunk;
});

process.stdin.on('end', async () => {
  try {
    const data = JSON.parse(input);
    const result = await layoutGraph(data);
    console.log(JSON.stringify(result));
    process.exit(0);
  } catch (err) {
    console.error(JSON.stringify({ error: err.message }));
    process.exit(1);
  }
});
