CREATE AVAILABILITY GROUP [{{ CLUSTER_NAME }}]
WITH (
    CLUSTER_TYPE = NONE
)
FOR DATABASE {{ DB_NAME }}
REPLICA ON 
{% for server in servers %}
    '{{ server }}' WITH (
        ENDPOINT_URL = 'TCP://{{ server }}:5022',
        AVAILABILITY_MODE = {% if loop.first %}SYNCHRONOUS_COMMIT{% else %}ASYNCHRONOUS_COMMIT{% endif %},
        FAILOVER_MODE = MANUAL,
        SEEDING_MODE = AUTOMATIC,
        SECONDARY_ROLE (ALLOW_CONNECTIONS = ALL)
    ){% if not loop.last %},{% endif %}
{% endfor %}
;
GO