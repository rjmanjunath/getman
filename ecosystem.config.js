// GETMAN production configuration reference.
// Do not execute this user-owned file as root.
// Authoritative production configuration:
// /opt/getman-pm2/ecosystem.production.config.cjs
module.exports = {
    "apps": [
        {
            "name": "getman-api-secure",
            "script": "/bin/bash",
            "args": [
                "/opt/getman-pm2/getman-api-secure-entry.sh"
            ],
            "cwd": "/opt/getman-pm2",
            "interpreter": "none",
            "instances": 1,
            "exec_mode": "fork",
            "watch": false,
            "autorestart": true,
            "restart_delay": 3000,
            "max_memory_restart": "300M",
            "min_uptime": 10000,
            "max_restarts": 5,
            "kill_timeout": 20000,
            "time": true
        },
        {
            "name": "getman-frontend-secure",
            "script": "/bin/bash",
            "args": [
                "/opt/getman-pm2/getman-gateway-runtime.sh",
                "production"
            ],
            "cwd": "/opt/getman-pm2",
            "interpreter": "none",
            "instances": 1,
            "exec_mode": "fork",
            "watch": false,
            "autorestart": true,
            "restart_delay": 3000,
            "max_memory_restart": "100M",
            "min_uptime": 10000,
            "max_restarts": 5,
            "kill_timeout": 10000,
            "time": true
        }
    ]
};
