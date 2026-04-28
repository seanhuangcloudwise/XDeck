#!/usr/bin/env node
/**
 * Dagre Layout Service
 * 
 * Accepts JSON input with graph definition and layout parameters.
 * Outputs JSON with positioned nodes and edge route_points.
 * 
 * Usage:
 *   echo '{"nodes": [...], "edges": [...], "config": {...}}' | node dagre-layout.js
 */

const dagre = require('dagre');

function layoutGraph(input) {
  const g = new dagre.graphlib.Graph();
  
  // Set graph attributes
  const config = input.config || {};
  g.setGraph({
    rankdir: config.rankdir || 'LR',
    nodesep: config.nodesep || 50,
    ranksep: config.ranksep || 50,
    edgesep: config.edgesep || 10,
    marginx: config.marginx || 0,
    marginy: config.marginy || 0,
  });
  
  g.setDefaultNodeLabel(() => ({}));
  g.setDefaultEdgeLabel(() => ({}));
  
  // Add nodes
  for (const node of input.nodes) {
    g.setNode(node.id, {
      width: node.width || 140,
      height: node.height || 48,
    });
  }
  
  // Add edges
  for (const edge of input.edges) {
    g.setEdge(edge.source, edge.target, {
      label: edge.type || '',
    });
  }
  
  // Run layout algorithm
  dagre.layout(g);
  
  // Extract results
  const result = {
    nodes: [],
    edges: [],
  };
  
  // Get positioned nodes
  for (const nodeId of g.nodes()) {
    const node = g.node(nodeId);
    result.nodes.push({
      id: nodeId,
      x: Math.round(node.x - node.width / 2),
      y: Math.round(node.y - node.height / 2),
      width: node.width,
      height: node.height,
    });
  }
  
  // Get edges with route points
  for (const edgeId of g.edges()) {
    const edge = g.edge(edgeId);
    const edges_input = input.edges.find(
      e => e.source === edgeId.v && e.target === edgeId.w
    );
    
    result.edges.push({
      id: edges_input?.id || `${edgeId.v}-${edgeId.w}`,
      type: edges_input?.type || '',
      source: edgeId.v,
      target: edgeId.w,
      route_points: (edge.points || []).map(p => [
        Math.round(p.x),
        Math.round(p.y),
      ]),
    });
  }
  
  return result;
}

// Read input from stdin
let input = '';

process.stdin.on('data', chunk => {
  input += chunk;
});

process.stdin.on('end', () => {
  try {
    const data = JSON.parse(input);
    const result = layoutGraph(data);
    console.log(JSON.stringify(result));
    process.exit(0);
  } catch (err) {
    console.error(JSON.stringify({ error: err.message }));
    process.exit(1);
  }
});
