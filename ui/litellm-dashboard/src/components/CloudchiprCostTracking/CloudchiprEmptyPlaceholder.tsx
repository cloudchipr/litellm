import { Empty, Typography, Button } from "antd";

const { Title, Paragraph } = Typography;

interface CloudchiprEmptyPlaceholderProps {
  startCreation: () => void;
}

export default function CloudchiprEmptyPlaceholder({ startCreation }: CloudchiprEmptyPlaceholderProps) {
  return (
    <div className="bg-white p-12 rounded-lg border border-dashed border-gray-300 text-center max-w-2xl mx-auto mt-8">
      <Empty
        image={Empty.PRESENTED_IMAGE_SIMPLE}
        description={
          <div className="space-y-2">
            <Title level={4}>No Cloudchipr Integration Found</Title>
            <Paragraph type="secondary" className="max-w-md mx-auto">
              Connect your Cloudchipr account to start tracking and analyzing your cloud costs directly from LiteLLM.
            </Paragraph>
          </div>
        }
      >
        <Button type="primary" size="large" onClick={startCreation} className="flex items-center gap-2 mx-auto mt-4">
          Add Cloudchipr Integration
        </Button>
      </Empty>
    </div>
  );
}
