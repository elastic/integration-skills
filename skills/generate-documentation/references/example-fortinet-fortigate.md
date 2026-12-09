# Fortinet FortiGate Firewall Logs Integration for Elastic

## Overview

The Fortinet FortiGate Firewall Logs integration for Elastic enables collection of traffic, UTM, event, and authentication logs from Fortinet FortiGate firewalls.

### Compatibility

This integration has been tested against FortiOS versions 6.x and 7.x up to 7.4.1. Later versions might work but haven't been tested.

This integration is compatible with Elastic Stack version 8.11.0 or later.

### How it works

This integration receives syslog data from FortiGate firewalls over TCP or UDP, or reads it from log files. You deploy Elastic Agent on a host that acts as a syslog receiver or that can read the log files. The agent forwards the logs to your Elastic deployment, where the integration's ingest pipelines parse them.

## What data does this integration collect?

The Fortinet FortiGate Firewall Logs integration collects the following types of logs:
- Traffic logs: firewall decisions to allow or deny traffic.
- UTM (Unified Threat Management) logs: events from the antivirus, web filter, application control, IPS, and DNS filter modules.
- Event logs: system events, high availability (HA) events, and configuration changes.
- Authentication logs: VPN, administrator, and user authentication events.

The `log` data stream collects all log types.

### Supported use cases

You can use this integration for the following:
- Real-time threat detection: detect and respond to threats found in firewall logs with Elastic Security.
- Network traffic analysis: visualize traffic patterns in Kibana dashboards to find anomalies.
- Compliance and auditing: keep a searchable archive of firewall logs for compliance requirements and security audits.
- Incident response: correlate firewall data with other security and observability data during investigations.

## What do I need to use this integration?

### Vendor prerequisites

You'll need the following on the FortiGate side:
- A FortiGate firewall with administrative access to configure syslog settings.
- Network connectivity between the FortiGate firewall and the Elastic Agent host on the syslog port you choose.

### Elastic prerequisites

You'll need the following on the Elastic side:
- Elastic Agent installed and enrolled in Fleet on a host that can receive the syslog traffic or read the log files.

## How do I deploy this integration?

### Agent-based deployment

Elastic Agent must be installed. For more details, check the Elastic Agent [installation instructions](https://www.elastic.co/guide/en/fleet/current/elastic-agent-installation.html). You can install only one Elastic Agent per host.

Elastic Agent is required to receive syslog data or read log files from FortiGate and ship the data to Elastic, where the integration's ingest pipelines process the events.

### Set up steps in Fortinet FortiGate Firewall Logs

You can configure FortiGate to send logs to Elastic Agent from the GUI or from the CLI.

#### For GUI configuration

To send logs from the FortiGate web-based manager:
1. Log in to the FortiGate web-based manager.
2. Navigate to **Log & Report** > **Log Settings**.
3. Enable **Send Logs to Syslog**.
4. In the IP address field, enter the IP address of the Elastic Agent host.
5. Select **Apply**.
6. Under **Log Settings**, make sure **Event Logging** and the log subtypes you want are enabled.

#### For CLI configuration

To send logs from the FortiGate CLI:
1. Log in to the FortiGate CLI.
2. Configure the syslog server settings. The default syslog port is 514 for UDP and TCP. For TCP with reliable syslog mode, set the format to `rfc6587`:

   ```text
   config log syslogd setting
       set status enable
       set server "<elastic_agent_ip>"
       set port <port>
       set mode reliable
       set format rfc6587
   end
   ```

3. Configure the log types and severity levels to send to the syslog server. Enable other UTM and event logs as you need them:

   ```text
   config log syslogd filter
       set severity information
       set forward-traffic enable
       set local-traffic enable
       set web enable
       set antivirus enable
   end
   ```

#### Vendor resources

Refer to the following FortiGate documentation:
- [FortiGate CLI Reference - Syslog Settings](https://docs.fortinet.com/document/fortigate/7.4.0/cli-reference/405620/config-log-syslogd-setting)

### Set up steps in Kibana

To add the integration in Kibana:
1. In Kibana, navigate to **Management** > **Integrations**.
2. Search for "Fortinet FortiGate Firewall Logs" and select the integration.
3. Select **Add Fortinet FortiGate Firewall Logs**.
4. Select an input type and enter its settings. This integration supports TCP, UDP, and log file inputs.
5. Assign the integration to an agent policy and select **Save and continue**.

Choose the setup instructions below that match your configuration. The input type must match how you configured FortiGate to send logs in the vendor setup steps.

#### Collecting logs from FortiGate using TCP

This input collects logs over a TCP socket. Configure the following settings:
- Listen Address: the bind address for the TCP listener, for example `localhost` or `0.0.0.0`.
- Listen Port: the TCP port to listen on, for example `9004`.
- Preserve original event: stores a raw copy of the original log in the `event.original` field.

Under **Advanced Options**, you can configure these optional settings:
- Internal/External interfaces: your network interfaces, used to map network direction.
- Internal networks: your internal network ranges. Defaults to private address spaces. Supports CIDR notation and named ranges such as `private`.
- SSL Configuration: SSL options for encrypted communication. Check the [SSL documentation](https://www.elastic.co/guide/en/beats/filebeat/current/configuration-ssl.html#ssl-common-config) for details.
- Custom TCP Options: `framing` sets how FortiGate frames messages and defaults to `rfc6587`, which FortiGate's reliable syslog mode requires. `max_message_size` sets the maximum log message size, for example `50KiB`. `max_connections` sets the maximum number of simultaneous connections.
- Timezone: an IANA time zone or offset, for example `+0200`, for logs without time zone information.
- Timezone Map: a mapping from time zone strings in the logs to IANA time zones.
- Processors: custom processors that add or drop event fields before parsing.

#### Collecting logs from FortiGate using UDP

This input collects logs over a UDP socket. Configure the following settings:
- Listen Address: the bind address for the UDP listener, for example `localhost` or `0.0.0.0`.
- Listen Port: the UDP port to listen on, for example `9004`.
- Preserve original event: stores a raw copy of the original log in the `event.original` field.

Under **Advanced Options**, you can configure these optional settings:
- Internal/External interfaces: your network interfaces, used to map network direction.
- Internal networks: your internal network ranges. Defaults to private address spaces.
- Custom UDP Options: `read_buffer` sets the UDP socket read buffer size, for example `100MiB`. `max_message_size` sets the maximum log message size, for example `50KiB`. `timeout` sets the socket read timeout, for example `300s`.
- Timezone: an IANA time zone or offset, for example `+0200`, for logs without time zone information.
- Timezone Map: a mapping from time zone strings in the logs to IANA time zones.
- Processors: custom processors that add or drop event fields before parsing.

#### Collecting logs from FortiGate using log files

This input reads logs from files on the Elastic Agent host. Configure the following settings:
- Paths: the log file paths to monitor, for example `/var/log/fortinet-firewall.log`.
- Preserve original event: stores a raw copy of the original log in the `event.original` field.

Under **Advanced Options**, you can configure these optional settings:
- Internal/External interfaces: your network interfaces, used to map network direction.
- Internal networks: your internal network ranges. Defaults to private address spaces.
- Timezone: an IANA time zone or offset, for example `+0200`, for logs without time zone information.
- Timezone Map: a mapping from time zone strings in the logs to IANA time zones.
- Processors: custom processors that add or drop event fields before parsing.

### Validation

To check that data is flowing:
1. On the FortiGate device, confirm that FortiGate sends logs to the Elastic Agent host.
2. Generate test traffic that the firewall logs.
3. In Kibana, navigate to **Discover**.
4. Enter `data_stream.dataset : "fortinet_fortigate.log"` in the search bar and check for documents with recent timestamps.
5. Navigate to **Analytics** > **Dashboards** and open the "Fortinet FortiGate Overview" dashboard to check that its visualizations show data.

## Troubleshooting

For help with Elastic ingest tools, check [Common problems](https://www.elastic.co/docs/troubleshoot/ingest/fleet/common-problems).

### Common configuration issues

The following issues are commonly encountered with this integration:
- No data is being collected:
  - Check network connectivity between the FortiGate firewall and the Elastic Agent host, for example with `ping` or `netcat`.
  - Make sure no firewall or network ACL blocks the syslog port.
  - Confirm that the listening port in the integration matches the destination port on the FortiGate device.
- TCP framing issues:
  - With TCP input in reliable syslog mode, set framing to `rfc6587` in both the FortiGate configuration and the integration settings. Mismatched framing causes parsing errors or lost logs.
- Long UDP messages are cut off:
  - Increase `max_message_size` under Custom UDP Options so it covers the largest FortiGate log message.
- The log file input collects no data:
  - Check that the Paths setting matches where FortiGate writes logs on the Elastic Agent host, and that Elastic Agent can read those files.

## Performance and scaling

For more information on architectures that can be used for scaling this integration, check the [Ingest Architectures](https://www.elastic.co/docs/manage-data/ingest/ingest-reference-architectures) documentation.

For large-scale syslog collection, place a load balancer or a dedicated syslog collector such as Logstash between the FortiGate devices and the Elastic Agents.

## Reference

### Inputs used

{{ inputDocs }}

### Vendor documentation links

The following FortiGate documentation gives general product information:
- [Fortinet Documentation Library](https://docs.fortinet.com/)
- [FortiGate Administration Guide](https://docs.fortinet.com/product/fortigate)

### Data streams

#### log

The `log` data stream provides events from FortiGate firewalls of the following types: traffic, UTM, event, and authentication logs.

##### log fields

{{ fields "log" }}

##### log sample event

{{ event "log" }}

{{ ilm }}

{{ transform }}
