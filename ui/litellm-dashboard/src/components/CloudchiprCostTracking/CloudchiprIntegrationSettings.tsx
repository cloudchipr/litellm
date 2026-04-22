import {
  useCloudchiprBackfillStatus,
  useStartCloudchiprBackfill,
} from "@/app/(dashboard)/hooks/cloudchipr/useCloudchiprBackfill";
import { useCloudchiprDryRun } from "@/app/(dashboard)/hooks/cloudchipr/useCloudchiprDryRun";
import { useCloudchiprExport } from "@/app/(dashboard)/hooks/cloudchipr/useCloudchiprExport";
import { useCloudchiprDeleteSettings } from "@/app/(dashboard)/hooks/cloudchipr/useCloudchiprSettings";
import useAuthorized from "@/app/(dashboard)/hooks/useAuthorized";
import DeleteResourceModal from "@/components/common_components/DeleteResourceModal";
import {
  Alert,
  Button,
  Card,
  DatePicker,
  Descriptions,
  Divider,
  Modal,
  Popconfirm,
  Progress,
  Tag,
} from "antd";
import dayjs, { Dayjs } from "dayjs";
import MessageManager from "@/components/molecules/message_manager";
import { CalendarClock, CheckCircle, Edit, Play, Trash2, Upload } from "lucide-react";
import { useMemo, useState } from "react";
import CloudchiprUpdateModal from "./CloudchiprUpdateModal";
import { CloudchiprSettings } from "./types";

interface CloudchiprIntegrationSettingsProps {
  settings: CloudchiprSettings;
  onSettingsUpdated: () => void;
}

export function CloudchiprIntegrationSettings({ settings, onSettingsUpdated }: CloudchiprIntegrationSettingsProps) {
  const { accessToken } = useAuthorized();
  const [isEditModalOpen, setIsEditModalOpen] = useState(false);
  const [isDeleteModalOpen, setIsDeleteModalOpen] = useState(false);
  const [isBackfillModalOpen, setIsBackfillModalOpen] = useState(false);
  const [backfillStart, setBackfillStart] = useState<Dayjs | null>(null);
  const [backfillEnd, setBackfillEnd] = useState<Dayjs | null>(null);

  const dryRunMutation = useCloudchiprDryRun(accessToken || "");
  const exportMutation = useCloudchiprExport(accessToken || "");
  const deleteMutation = useCloudchiprDeleteSettings(accessToken || "");
  const backfillMutation = useStartCloudchiprBackfill(accessToken || "");
  const backfillStatusQuery = useCloudchiprBackfillStatus(accessToken || "");

  const backfillStatus = backfillStatusQuery.data;
  const isBackfillRunning = backfillStatus?.status === "running";
  const backfillProgressPercent = useMemo(() => {
    if (!backfillStatus || !backfillStatus.total_days) return 0;
    return Math.min(100, Math.round((backfillStatus.days_done / backfillStatus.total_days) * 100));
  }, [backfillStatus]);

  const handleDryRun = () => {
    if (!accessToken) return;

    dryRunMutation.mutate(
      { limit: 10 },
      {
        onSuccess: () => {
          MessageManager.success("Dry run completed successfully");
        },
        onError: (error) => {
          MessageManager.error(error?.message || "Failed to perform dry run");
        },
      },
    );
  };

  const dryRunResult = dryRunMutation.data ? JSON.stringify(dryRunMutation.data, null, 2) : null;

  const handleExport = () => {
    if (!accessToken) return;

    const now = new Date();
    const startOfDayUtc = new Date(
      Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate()),
    );

    exportMutation.mutate(
      {
        operation: "replace_hourly",
        start_time_utc: startOfDayUtc.toISOString(),
        end_time_utc: now.toISOString(),
      },
      {
        onSuccess: () => {
          MessageManager.success("Data successfully exported to Cloudchipr");
        },
        onError: (error) => {
          MessageManager.error(error?.message || "Failed to export data");
        },
      },
    );
  };

  const handleEdit = () => {
    setIsEditModalOpen(true);
  };

  const handleEditModalOk = async () => {
    setIsEditModalOpen(false);
    onSettingsUpdated();
  };

  const handleEditModalCancel = () => {
    setIsEditModalOpen(false);
  };

  const handleDeleteClick = () => {
    setIsDeleteModalOpen(true);
  };

  const handleDeleteConfirm = () => {
    if (!accessToken) return;

    deleteMutation.mutate(undefined, {
      onSuccess: () => {
        MessageManager.success("Cloudchipr integration deleted successfully");
        setIsDeleteModalOpen(false);
        onSettingsUpdated();
      },
      onError: (error) => {
        MessageManager.error(error?.message || "Failed to delete Cloudchipr integration");
      },
    });
  };

  const handleDeleteCancel = () => {
    setIsDeleteModalOpen(false);
  };

  const handleOpenBackfillModal = () => {
    const defaultEnd = dayjs().startOf("day");
    let defaultStart: Dayjs | null = null;
    const lastThrough = backfillStatus?.last_backfill_through_date;
    if (lastThrough) {
      const parsed = dayjs(lastThrough, "YYYY-MM-DD");
      if (parsed.isValid()) defaultStart = parsed.add(1, "day");
    }
    setBackfillStart(defaultStart);
    setBackfillEnd(defaultEnd);
    setIsBackfillModalOpen(true);
  };

  const handleBackfillCancel = () => {
    setIsBackfillModalOpen(false);
  };

  const handleBackfillConfirm = () => {
    if (!accessToken) return;
    if (backfillStart && backfillEnd && backfillStart.isAfter(backfillEnd)) {
      MessageManager.error("Start date must be on or before end date");
      return;
    }

    backfillMutation.mutate(
      {
        ...(backfillStart && { start_date: backfillStart.format("YYYY-MM-DD") }),
        ...(backfillEnd && { end_date: backfillEnd.format("YYYY-MM-DD") }),
      },
      {
        onSuccess: (data) => {
          if (data.already_running) {
            MessageManager.info(`Backfill already running (job ${data.job_id.slice(0, 8)})`);
          } else {
            MessageManager.success("Cloudchipr backfill started");
          }
          setIsBackfillModalOpen(false);
          backfillStatusQuery.refetch();
        },
        onError: (error) => {
          MessageManager.error(error?.message || "Failed to start backfill");
        },
      },
    );
  };

  return (
    <>
      <div className="space-y-6 w-full max-w-4xl mx-auto">
        <Card
          title={
            <div className="flex items-center gap-2">
              <span className="text-lg font-semibold">Cloudchipr Configuration</span>
              <Tag color="success" className="ml-2 capitalize">
                {settings.status || "Active"}
              </Tag>
            </div>
          }
          extra={
            <div className="flex gap-2">
              <Button icon={<Edit size={16} />} onClick={handleEdit} className="flex items-center gap-2">
                Edit
              </Button>
              <Button
                danger
                icon={<Trash2 size={16} />}
                onClick={handleDeleteClick}
                className="flex items-center gap-2"
              >
                Delete
              </Button>
            </div>
          }
          className="shadow-sm"
        >
          <Descriptions
            bordered
            column={{
              xxl: 1,
              xl: 1,
              lg: 1,
              md: 1,
              sm: 1,
              xs: 1,
            }}
          >
            <Descriptions.Item label="API Key (Redacted)">
              <span className="font-mono text-gray-600">
                {settings.api_key_masked || <span className="text-gray-400 italic">Not configured</span>}
              </span>
            </Descriptions.Item>
            <Descriptions.Item label="Connection ID">
              <span className="font-mono text-gray-600">
                {settings.connection_id || <span className="text-gray-400 italic">Not configured</span>}
              </span>
            </Descriptions.Item>
            <Descriptions.Item label="Timezone">
              {settings.timezone || <span className="text-gray-400 italic">Default (UTC)</span>}
            </Descriptions.Item>
          </Descriptions>

          <Divider orientation="left" className="text-gray-500">
            Actions
          </Divider>

          <div className="flex flex-wrap gap-4 mb-6">
            <Button
              onClick={handleDryRun}
              loading={dryRunMutation.isPending}
              icon={<Play size={16} />}
              className="flex items-center gap-2"
            >
              Run Dry Run Simulation
            </Button>

            <Popconfirm
              title="Export Data to Cloudchipr"
              description="This will push the current accumulated cost data to Cloudchipr. Continue?"
              onConfirm={handleExport}
              okText="Export"
              cancelText="Cancel"
              disabled={isBackfillRunning}
            >
              <Button
                type="primary"
                loading={exportMutation.isPending}
                disabled={isBackfillRunning}
                icon={<Upload size={16} />}
                className="flex items-center gap-2"
              >
                Export Data Now
              </Button>
            </Popconfirm>

            <Button
              onClick={handleOpenBackfillModal}
              loading={backfillMutation.isPending}
              disabled={isBackfillRunning}
              icon={<CalendarClock size={16} />}
              className="flex items-center gap-2"
            >
              Backfill Historical Data
            </Button>
          </div>

          {isBackfillRunning && backfillStatus ? (
            <Alert
              type="info"
              showIcon
              className="mb-4"
              message={`Backfilling ${backfillStatus.start_date} → ${backfillStatus.end_date}`}
              description={
                <div className="mt-1">
                  <Progress
                    percent={backfillProgressPercent}
                    status="active"
                    format={() => `${backfillStatus.days_done}/${backfillStatus.total_days} days`}
                  />
                  {backfillStatus.current_date && (
                    <div className="text-xs text-gray-500 mt-1">
                      Current day: {backfillStatus.current_date}
                    </div>
                  )}
                </div>
              }
            />
          ) : backfillStatus?.last_backfill_completed_at ? (
            <div className="mb-4 text-sm text-gray-500">
              Last backfill completed{" "}
              {dayjs(backfillStatus.last_backfill_completed_at).format("YYYY-MM-DD HH:mm")} UTC
              {backfillStatus.last_backfill_through_date
                ? ` (through ${backfillStatus.last_backfill_through_date})`
                : ""}
              {backfillStatus.status === "completed_with_errors" && backfillStatus.errors.length > 0
                ? ` — ${backfillStatus.errors.length} day(s) errored`
                : backfillStatus.status === "failed"
                  ? " — failed"
                  : ""}
            </div>
          ) : null}

          {dryRunResult && (
            <div className="mt-6 animate-in fade-in slide-in-from-top-4 duration-300">
              <Alert
                message="Dry Run Results"
                description={
                  <div className="mt-2">
                    <p className="mb-2 text-gray-600">Simulation output for connection: {settings.connection_id}</p>
                    <pre className="bg-gray-50 p-4 rounded-md border border-gray-200 overflow-x-auto text-xs font-mono text-gray-800">
                      {dryRunResult}
                    </pre>
                  </div>
                }
                type="info"
                showIcon
                icon={<CheckCircle className="text-blue-500" />}
              />
            </div>
          )}
        </Card>
      </div>

      <CloudchiprUpdateModal
        open={isEditModalOpen}
        onOk={handleEditModalOk}
        onCancel={handleEditModalCancel}
        settings={settings}
      />

      <Modal
        title="Backfill Historical Data"
        open={isBackfillModalOpen}
        onOk={handleBackfillConfirm}
        onCancel={handleBackfillCancel}
        confirmLoading={backfillMutation.isPending}
        okText="Start Backfill"
      >
        <div className="text-sm text-gray-600 mb-4">
          Re-exports per-day spend for the selected date range using the
          <code className="mx-1 bg-gray-100 px-1 rounded">replace_hourly</code>
          operation. Leave the start date empty to begin from the earliest
          available daily-spend record (or the day after the last completed
          backfill).
        </div>
        <div className="flex flex-col gap-3">
          <div>
            <div className="text-xs text-gray-500 mb-1">Start date (UTC)</div>
            <DatePicker
              value={backfillStart}
              onChange={(v) => setBackfillStart(v)}
              className="w-full"
              allowClear
              placeholder="Earliest available"
            />
          </div>
          <div>
            <div className="text-xs text-gray-500 mb-1">End date (UTC)</div>
            <DatePicker
              value={backfillEnd}
              onChange={(v) => setBackfillEnd(v)}
              className="w-full"
              allowClear
              placeholder="Today"
            />
          </div>
        </div>
      </Modal>

      <DeleteResourceModal
        isOpen={isDeleteModalOpen}
        title="Delete Cloudchipr Integration?"
        message="Are you sure you want to delete this Cloudchipr integration? All associated settings and configurations will be permanently removed."
        resourceInformationTitle="Integration Details"
        resourceInformation={[
          {
            label: "Connection ID",
            value: settings.connection_id,
            code: true,
          },
          {
            label: "Timezone",
            value: settings.timezone || "Default (UTC)",
          },
        ]}
        onCancel={handleDeleteCancel}
        onOk={handleDeleteConfirm}
        confirmLoading={deleteMutation.isPending}
      />
    </>
  );
}
