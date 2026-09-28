import type { WorkflowDefinitionV2DTO } from '@/workflow/v2Model'

// Normalized from the executable PostgreSQL cross-path fixture; child pin is published v2.
export default {
  "schema_version": "2",
  "workflow_id": "cross_path",
  "kind": "task",
  "name": "Rich task",
  "description": "before editing",
  "status": "draft",
  "entry_point": "route",
  "version": 1,
  "inputs": [
    {
      "key": "items",
      "type": "list",
      "required": true,
      "default": null,
      "description": "",
      "fields": null
    }
  ],
  "outputs": [
    {
      "key": "value",
      "type": "list",
      "required": true,
      "default": null,
      "description": "",
      "fields": null
    }
  ],
  "features": {
    "memory": null,
    "streaming": false,
    "timeout": 600,
    "allow_private_networks": true
  },
  "config": {
    "nested": {
      "list": [
        1,
        {
          "keep": true
        }
      ]
    }
  },
  "secrets": {
    "token": {
      "env": "P6_TEST_TOKEN",
      "provider": null
    }
  },
  "state": {
    "history": {
      "type": "list",
      "default": [],
      "reducer": "add"
    }
  },
  "max_cycles": 9,
  "nodes": [
    {
      "key": "route",
      "type": "python",
      "name": "same name",
      "inputs": {},
      "config": {
        "code": "def main():\n    return {'flag': True}",
        "sandboxed": false
      },
      "outputs": [
        {
          "key": "flag",
          "type": "bool",
          "required": true,
          "default": null,
          "description": "",
          "fields": null
        }
      ],
      "is_answer": false
    },
    {
      "key": "loop",
      "type": "loop",
      "name": "",
      "inputs": {},
      "config": {
        "items": {
          "ref": [
            "input",
            "items"
          ]
        },
        "body": [
          "call_child"
        ],
        "parallel": true,
        "max_iterations": 3,
        "max_concurrency": 2,
        "raise_on_max": true
      },
      "outputs": [
        {
          "key": "collected",
          "type": "list",
          "required": true,
          "default": null,
          "description": "",
          "fields": null
        }
      ],
      "is_answer": false
    },
    {
      "key": "call_child",
      "type": "subworkflow",
      "name": "same name",
      "inputs": {},
      "config": {
        "workflow_id": "child",
        "version": 2,
        "inputs_mapping": {},
        "timeout": 600
      },
      "outputs": [
        {
          "key": "value",
          "type": "str",
          "required": true,
          "default": null,
          "description": "",
          "fields": null
        }
      ],
      "is_answer": false
    },
    {
      "key": "finish",
      "type": "python",
      "name": "",
      "inputs": {
        "rows": {
          "ref": [
            "nodes",
            "loop",
            "outputs",
            "collected"
          ]
        }
      },
      "config": {
        "code": "def main(rows):\n    return {'value': rows}",
        "sandboxed": false
      },
      "outputs": [
        {
          "key": "value",
          "type": "list",
          "required": true,
          "default": null,
          "description": "",
          "fields": null
        }
      ],
      "is_answer": false
    }
  ],
  "edges": [
    {
      "source": "route",
      "target": "loop",
      "condition": {
        "op": "eq",
        "left": {
          "ref": [
            "nodes",
            "route",
            "outputs",
            "flag"
          ]
        },
        "right": true
      },
      "label": "yes"
    },
    {
      "source": "route",
      "target": "loop",
      "condition": {
        "op": "eq",
        "left": {
          "ref": [
            "nodes",
            "route",
            "outputs",
            "flag"
          ]
        },
        "right": false
      },
      "label": "no"
    },
    {
      "source": "loop",
      "target": "finish",
      "condition": null,
      "label": null
    },
    {
      "source": "finish",
      "target": "END",
      "condition": null,
      "label": null
    }
  ],
  "ui_layout": {
    "nodes": {
      "route": {
        "x": 1,
        "y": 2
      }
    },
    "viewport": {
      "zoom": 0.8
    }
  }
} satisfies WorkflowDefinitionV2DTO
